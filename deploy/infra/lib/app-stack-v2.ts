import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as elbv2 from 'aws-cdk-lib/aws-elasticloadbalancingv2';
import * as elbv2_targets from 'aws-cdk-lib/aws-elasticloadbalancingv2-targets';
import * as acm from 'aws-cdk-lib/aws-certificatemanager';
import * as route53 from 'aws-cdk-lib/aws-route53';
import * as targets from 'aws-cdk-lib/aws-route53-targets';
import * as secretsmanager from 'aws-cdk-lib/aws-secretsmanager';
import { Construct } from 'constructs';
import { CONFIG_V2 } from './config';

export interface AppStackV2Props extends cdk.StackProps {
  vpc: ec2.Vpc;
  albSg: ec2.SecurityGroup;
  ec2Sg: ec2.SecurityGroup;
}

export class AppStackV2 extends cdk.Stack {
  constructor(scope: Construct, id: string, props: AppStackV2Props) {
    super(scope, id, props);

    const fqdn = `${CONFIG_V2.appSubdomain}.${CONFIG_V2.domainName}`;

    // ---------------------------------------------------------------
    // Secrets Manager — stores API keys
    // ---------------------------------------------------------------
    const secrets = new secretsmanager.Secret(this, 'OpenemrV2Secrets', {
      secretName: `${CONFIG_V2.projectName}/api-keys`,
      description: 'API keys for OpenEMR V2 AI agent',
      secretObjectValue: {
        OPENAI_API_KEY: cdk.SecretValue.unsafePlainText('REPLACE_ME'),
        LANGCHAIN_API_KEY: cdk.SecretValue.unsafePlainText('REPLACE_ME'),
      },
    });

    // ---------------------------------------------------------------
    // ACM certificate + Route53
    // ---------------------------------------------------------------
    const hostedZone = route53.HostedZone.fromHostedZoneAttributes(this, 'HostedZone', {
      hostedZoneId: CONFIG_V2.hostedZoneId,
      zoneName: CONFIG_V2.domainName,
    });

    const certificate = new acm.Certificate(this, 'OpenemrV2Cert', {
      domainName: fqdn,
      validation: acm.CertificateValidation.fromDns(hostedZone),
    });

    // ---------------------------------------------------------------
    // Application Load Balancer
    // ---------------------------------------------------------------
    const alb = new elbv2.ApplicationLoadBalancer(this, 'OpenemrV2Alb', {
      vpc: props.vpc,
      internetFacing: true,
      securityGroup: props.albSg,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
    });

    // ---------------------------------------------------------------
    // IAM role for EC2
    // ---------------------------------------------------------------
    const role = new iam.Role(this, 'Ec2Role', {
      assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
      description: 'Role for OpenEMR V2 EC2 instance',
    });
    secrets.grantRead(role);
    role.addManagedPolicy(
      iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')
    );

    // ---------------------------------------------------------------
    // Key pair + AMI
    // ---------------------------------------------------------------
    const keyPair = new ec2.KeyPair(this, 'OpenemrV2KeyPair', {
      keyPairName: `${CONFIG_V2.projectName}-key`,
    });

    const ami = ec2.MachineImage.latestAmazonLinux2023({
      cpuType: ec2.AmazonLinuxCpuType.X86_64,
    });

    // ---------------------------------------------------------------
    // User data
    // ---------------------------------------------------------------
    const userData = ec2.UserData.forLinux();
    userData.addCommands(
      'set -euxo pipefail',
      '',
      '# Install Docker + jq',
      'dnf install -y docker git jq',
      'systemctl enable docker',
      'systemctl start docker',
      'usermod -aG docker ec2-user',
      '',
      '# Install Docker Compose + Buildx plugins',
      'mkdir -p /usr/local/lib/docker/cli-plugins',
      "COMPOSE_VERSION=$(curl -s https://api.github.com/repos/docker/compose/releases/latest | grep tag_name | cut -d'\"' -f4)",
      'curl -SL "https://github.com/docker/compose/releases/download/${COMPOSE_VERSION}/docker-compose-linux-x86_64" -o /usr/local/lib/docker/cli-plugins/docker-compose',
      'chmod +x /usr/local/lib/docker/cli-plugins/docker-compose',
      "BUILDX_VERSION=$(curl -s https://api.github.com/repos/docker/buildx/releases/latest | grep tag_name | cut -d'\"' -f4)",
      'curl -SL "https://github.com/docker/buildx/releases/download/${BUILDX_VERSION}/buildx-${BUILDX_VERSION}.linux-amd64" -o /usr/local/lib/docker/cli-plugins/docker-buildx',
      'chmod +x /usr/local/lib/docker/cli-plugins/docker-buildx',
      '',
      '# Clone the repo',
      'cd /home/ec2-user',
      `git clone https://github.com/${CONFIG_V2.githubRepo}.git app`,
      'chown -R ec2-user:ec2-user app',
      '',
      '# Fetch secrets from Secrets Manager (IMDSv2 for region)',
      'TOKEN=$(curl -s -X PUT "http://169.254.169.254/latest/api/token" -H "X-aws-ec2-metadata-token-ttl-seconds: 21600")',
      'AZ=$(curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/placement/availability-zone)',
      'REGION=${AZ%?}',
      `SECRET_ARN="${secrets.secretArn}"`,
      'SECRET_JSON=$(aws secretsmanager get-secret-value --secret-id "$SECRET_ARN" --region "$REGION" --query SecretString --output text)',
      '',
      '# Write deploy/.env (hex password to avoid URL-encoding issues in password grant)',
      'cd /home/ec2-user/app/deploy',
      "OPENAI_KEY=$(echo \"$SECRET_JSON\" | python3 -c \"import sys,json; print(json.load(sys.stdin)['OPENAI_API_KEY'])\")",
      "LANGCHAIN_KEY=$(echo \"$SECRET_JSON\" | python3 -c \"import sys,json; print(json.load(sys.stdin)['LANGCHAIN_API_KEY'])\")",
      'cat > .env <<ENVEOF',
      'OPENAI_API_KEY=${OPENAI_KEY}',
      'LANGCHAIN_API_KEY=${LANGCHAIN_KEY}',
      `DOMAIN_NAME=${fqdn}`,
      'MYSQL_ROOT_PASSWORD=$(openssl rand -hex 16)',
      'OE_PASS=$(openssl rand -hex 16)',
      'USE_MOCK_DATA=false',
      'ENVEOF',
      'chown ec2-user:ec2-user .env',
      'chmod 600 .env',
      '',
      '# Start services',
      'docker compose up -d',
      '',
      '# V2 bootstrap: register module, bootstrap OAuth2',
      '# Write bootstrap script to file (avoids quoting issues with bash -c)',
      'cat > /home/ec2-user/app/deploy/bootstrap.sh << \'BOOTSTRAPEOF\'',
      '#!/bin/bash',
      'set -euxo pipefail',
      'cd /home/ec2-user/app/deploy',
      '',
      '# Source .env to get OE_PASS',
      'set -a && eval "$(< .env)" && set +a',
      '',
      '# Wait for OpenEMR to be healthy',
      'for i in $(seq 1 60); do',
      '  if docker compose exec -T openemr curl -sf --insecure https://localhost/apis/default/fhir/metadata > /dev/null 2>&1; then',
      '    echo "[$(date)] OpenEMR is healthy"',
      '    break',
      '  fi',
      '  echo "[$(date)] Waiting for OpenEMR... (attempt $i/60)"',
      '  sleep 10',
      'done',
      '',
      '# Register AI Assistant module in modules table',
      'echo "[$(date)] Registering AI Assistant module..."',
      `docker compose exec -T mysql mariadb -u openemr -popenemr openemr -e "`,
      `  INSERT INTO modules (mod_name, mod_active, mod_ui_name, mod_relative_link, mod_directory, directory, type, date, sql_version, acl_version)`,
      `  SELECT 'oe-module-ai-assistant', 1, 'AI Assistant', 'public/index.php', 'oe-module-ai-assistant', 'oe-module-ai-assistant', 0, NOW(), '0', '0'`,
      `  FROM DUAL WHERE NOT EXISTS (`,
      `    SELECT 1 FROM modules WHERE mod_directory = 'oe-module-ai-assistant'`,
      '  );',
      '"',
      '',
      '# Set oe_ai_agent_url global',
      'echo "[$(date)] Setting oe_ai_agent_url global..."',
      `docker compose exec -T mysql mariadb -u openemr -popenemr openemr -e "`,
      `  INSERT INTO globals (gl_name, gl_index, gl_value)`,
      `  VALUES ('oe_ai_agent_url', 0, 'http://ai-agent:8000')`,
      `  ON DUPLICATE KEY UPDATE gl_value = 'http://ai-agent:8000';`,
      '"',
      '',
      '# Register OAuth2 client (curl from inside openemr container to avoid TLS issues)',
      'echo "[$(date)] Registering OAuth2 client..."',
      'REG_RESPONSE=$(docker compose exec -T openemr curl -sk -X POST https://localhost/oauth2/default/registration \\',
      '  -H "Content-Type: application/json" \\',
      '  -d \'{"application_type":"private","redirect_uris":["https://localhost"],"post_logout_redirect_uris":["https://localhost"],"client_name":"AI Agent","token_endpoint_auth_method":"client_secret_post","contacts":["admin@localhost"],"scope":"openid api:fhir user/AllergyIntolerance.read user/Condition.read user/Encounter.read user/Immunization.read user/MedicationRequest.read user/Observation.read user/Patient.read user/Procedure.read"}\')',
      '',
      'CLIENT_ID=$(echo "$REG_RESPONSE" | jq -r .client_id)',
      'CLIENT_SECRET=$(echo "$REG_RESPONSE" | jq -r .client_secret)',
      'echo "[$(date)] OAuth2 client registered: $CLIENT_ID"',
      '',
      '# Enable the OAuth2 client in DB',
      'echo "[$(date)] Enabling OAuth2 client..."',
      'docker compose exec -T mysql mariadb -u openemr -popenemr openemr -e "UPDATE oauth_clients SET is_enabled = 1 WHERE client_id = \'$CLIENT_ID\';"',
      '',
      '# Get tokens via password grant',
      'echo "[$(date)] Getting tokens via password grant..."',
      'TOKEN_RESPONSE=$(docker compose exec -T openemr curl -sk -X POST https://localhost/oauth2/default/token \\',
      '  -H "Content-Type: application/x-www-form-urlencoded" \\',
      '  -d "grant_type=password&client_id=${CLIENT_ID}&client_secret=${CLIENT_SECRET}&user_role=users&username=admin&password=${OE_PASS}&scope=openid api:fhir user/AllergyIntolerance.read user/Condition.read user/Encounter.read user/Immunization.read user/MedicationRequest.read user/Observation.read user/Patient.read user/Procedure.read")',
      '',
      'ACCESS_TOKEN=$(echo "$TOKEN_RESPONSE" | jq -r .access_token)',
      'REFRESH_TOKEN=$(echo "$TOKEN_RESPONSE" | jq -r .refresh_token)',
      '',
      'if [ "$ACCESS_TOKEN" = "null" ] || [ -z "$ACCESS_TOKEN" ]; then',
      '  echo "[$(date)] ERROR: Failed to get access token. Response: $TOKEN_RESPONSE"',
      '  exit 1',
      'fi',
      'echo "[$(date)] Got access token (${#ACCESS_TOKEN} chars)"',
      '',
      '# Write tokens to ai-agent volume',
      'echo "[$(date)] Writing tokens to ai-agent..."',
      'docker compose exec -T ai-agent sh -c "cat > /data/.env.local" <<TOKENEOF',
      'OPENEMR_CLIENT_ID=${CLIENT_ID}',
      'OPENEMR_CLIENT_SECRET=${CLIENT_SECRET}',
      'OPENEMR_ACCESS_TOKEN=${ACCESS_TOKEN}',
      'OPENEMR_REFRESH_TOKEN=${REFRESH_TOKEN}',
      'TOKENEOF',
      '',
      '# Restart ai-agent to pick up the new tokens',
      'echo "[$(date)] Restarting ai-agent..."',
      'docker compose restart ai-agent',
      '',
      'echo "[$(date)] V2 bootstrap complete"',
      'BOOTSTRAPEOF',
      'chmod +x /home/ec2-user/app/deploy/bootstrap.sh',
      'chown ec2-user:ec2-user /home/ec2-user/app/deploy/bootstrap.sh',
      '',
      '# Run bootstrap in background',
      'nohup bash /home/ec2-user/app/deploy/bootstrap.sh >> /home/ec2-user/app/deploy/bootstrap.log 2>&1 &',
    );

    // ---------------------------------------------------------------
    // EC2 instance
    // ---------------------------------------------------------------
    const instance = new ec2.Instance(this, 'OpenemrV2Instance', {
      vpc: props.vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
      instanceType: new ec2.InstanceType(CONFIG_V2.instanceType),
      machineImage: ami,
      securityGroup: props.ec2Sg,
      role,
      userData,
      keyPair,
      blockDevices: [
        {
          deviceName: '/dev/xvda',
          volume: ec2.BlockDeviceVolume.ebs(CONFIG_V2.volumeSize, {
            volumeType: ec2.EbsDeviceVolumeType.GP3,
            encrypted: true,
          }),
        },
      ],
    });

    // ---------------------------------------------------------------
    // Target groups + listener rules
    // ---------------------------------------------------------------

    // OpenEMR target group (HTTPS, port 443)
    const openemrTg = new elbv2.ApplicationTargetGroup(this, 'OpenemrV2Tg', {
      vpc: props.vpc,
      port: 443,
      protocol: elbv2.ApplicationProtocol.HTTPS,
      targetType: elbv2.TargetType.INSTANCE,
      targets: [new elbv2_targets.InstanceTarget(instance, 443)],
      healthCheck: {
        path: '/apis/default/fhir/metadata',
        protocol: elbv2.Protocol.HTTPS,
        healthyHttpCodes: '200',
        interval: cdk.Duration.seconds(30),
        timeout: cdk.Duration.seconds(10),
        healthyThresholdCount: 2,
        unhealthyThresholdCount: 3,
      },
      deregistrationDelay: cdk.Duration.seconds(30),
    });

    // AI Agent target group (HTTP, port 8000)
    const aiAgentTg = new elbv2.ApplicationTargetGroup(this, 'AiAgentV2Tg', {
      vpc: props.vpc,
      port: 8000,
      protocol: elbv2.ApplicationProtocol.HTTP,
      targetType: elbv2.TargetType.INSTANCE,
      targets: [new elbv2_targets.InstanceTarget(instance, 8000)],
      healthCheck: {
        path: '/api/health',
        protocol: elbv2.Protocol.HTTP,
        healthyHttpCodes: '200',
        interval: cdk.Duration.seconds(30),
        timeout: cdk.Duration.seconds(5),
        healthyThresholdCount: 2,
        unhealthyThresholdCount: 3,
      },
      deregistrationDelay: cdk.Duration.seconds(30),
    });

    // HTTPS listener with path-based routing
    const httpsListener = alb.addListener('HttpsListener', {
      port: 443,
      protocol: elbv2.ApplicationProtocol.HTTPS,
      certificates: [certificate],
      sslPolicy: elbv2.SslPolicy.TLS12,
      defaultTargetGroups: [openemrTg],
    });

    // Route /api/* to AI agent
    httpsListener.addTargetGroups('AiAgentRule', {
      targetGroups: [aiAgentTg],
      priority: 10,
      conditions: [
        elbv2.ListenerCondition.pathPatterns(['/api/*']),
      ],
    });

    // HTTP → HTTPS redirect
    alb.addListener('HttpListener', {
      port: 80,
      protocol: elbv2.ApplicationProtocol.HTTP,
      defaultAction: elbv2.ListenerAction.redirect({
        protocol: 'HTTPS',
        port: '443',
        permanent: true,
      }),
    });

    // ---------------------------------------------------------------
    // Route53 A record → ALB
    // ---------------------------------------------------------------
    new route53.ARecord(this, 'AppDnsRecord', {
      zone: hostedZone,
      recordName: CONFIG_V2.appSubdomain,
      target: route53.RecordTarget.fromAlias(
        new targets.LoadBalancerTarget(alb)
      ),
    });

    // ---------------------------------------------------------------
    // Outputs
    // ---------------------------------------------------------------
    new cdk.CfnOutput(this, 'AlbDnsName', {
      value: alb.loadBalancerDnsName,
      exportName: `${CONFIG_V2.projectName}-alb-dns`,
    });

    new cdk.CfnOutput(this, 'AppUrl', {
      value: `https://${fqdn}`,
      exportName: `${CONFIG_V2.projectName}-app-url`,
    });

    new cdk.CfnOutput(this, 'InstanceId', {
      value: instance.instanceId,
      exportName: `${CONFIG_V2.projectName}-instance-id`,
    });

    new cdk.CfnOutput(this, 'PublicIp', {
      value: instance.instancePublicIp,
      exportName: `${CONFIG_V2.projectName}-public-ip`,
    });

    new cdk.CfnOutput(this, 'SecretsArn', {
      value: secrets.secretArn,
      exportName: `${CONFIG_V2.projectName}-secrets-arn`,
    });
  }
}
