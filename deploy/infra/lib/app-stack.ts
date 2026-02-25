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
import { CONFIG } from './config';

export interface AppStackProps extends cdk.StackProps {
  vpc: ec2.Vpc;
  albSg: ec2.SecurityGroup;
  ec2Sg: ec2.SecurityGroup;
}

export class AppStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props: AppStackProps) {
    super(scope, id, props);

    const fqdn = `${CONFIG.appSubdomain}.${CONFIG.domainName}`;

    // ---------------------------------------------------------------
    // Secrets Manager — stores API keys
    // ---------------------------------------------------------------
    const secrets = new secretsmanager.Secret(this, 'OpenemrSecrets', {
      secretName: `${CONFIG.projectName}/api-keys`,
      description: 'API keys for OpenEMR AI agent',
      secretObjectValue: {
        OPENAI_API_KEY: cdk.SecretValue.unsafePlainText('REPLACE_ME'),
        LANGCHAIN_API_KEY: cdk.SecretValue.unsafePlainText('REPLACE_ME'),
      },
    });

    // ---------------------------------------------------------------
    // ACM certificate + Route53
    // ---------------------------------------------------------------
    const hostedZone = route53.HostedZone.fromHostedZoneAttributes(this, 'HostedZone', {
      hostedZoneId: CONFIG.hostedZoneId,
      zoneName: CONFIG.domainName,
    });

    const certificate = new acm.Certificate(this, 'OpenemrCert', {
      domainName: fqdn,
      validation: acm.CertificateValidation.fromDns(hostedZone),
    });

    // ---------------------------------------------------------------
    // Application Load Balancer
    // ---------------------------------------------------------------
    const alb = new elbv2.ApplicationLoadBalancer(this, 'OpenemrAlb', {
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
      description: 'Role for OpenEMR EC2 instance',
    });
    secrets.grantRead(role);
    role.addManagedPolicy(
      iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')
    );

    // ---------------------------------------------------------------
    // Key pair + AMI
    // ---------------------------------------------------------------
    const keyPair = new ec2.KeyPair(this, 'OpenemrKeyPair', {
      keyPairName: `${CONFIG.projectName}-key`,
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
      '# Install Docker',
      'dnf install -y docker git',
      'systemctl enable docker',
      'systemctl start docker',
      'usermod -aG docker ec2-user',
      '',
      '# Install Docker Compose plugin',
      'mkdir -p /usr/local/lib/docker/cli-plugins',
      "COMPOSE_VERSION=$(curl -s https://api.github.com/repos/docker/compose/releases/latest | grep tag_name | cut -d'\"' -f4)",
      'curl -SL "https://github.com/docker/compose/releases/download/${COMPOSE_VERSION}/docker-compose-linux-x86_64" -o /usr/local/lib/docker/cli-plugins/docker-compose',
      'chmod +x /usr/local/lib/docker/cli-plugins/docker-compose',
      '',
      '# Clone the repo',
      'cd /home/ec2-user',
      `git clone https://github.com/${CONFIG.githubRepo}.git app`,
      'chown -R ec2-user:ec2-user app',
      '',
      '# Fetch secrets from Secrets Manager (IMDSv2 for region)',
      'TOKEN=$(curl -s -X PUT "http://169.254.169.254/latest/api/token" -H "X-aws-ec2-metadata-token-ttl-seconds: 21600")',
      'AZ=$(curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/placement/availability-zone)',
      'REGION=${AZ%?}',
      `SECRET_ARN="${secrets.secretArn}"`,
      'SECRET_JSON=$(aws secretsmanager get-secret-value --secret-id "$SECRET_ARN" --region "$REGION" --query SecretString --output text)',
      '',
      '# Write deploy/.env',
      'cd /home/ec2-user/app/deploy',
      "OPENAI_KEY=$(echo \"$SECRET_JSON\" | python3 -c \"import sys,json; print(json.load(sys.stdin)['OPENAI_API_KEY'])\")",
      "LANGCHAIN_KEY=$(echo \"$SECRET_JSON\" | python3 -c \"import sys,json; print(json.load(sys.stdin)['LANGCHAIN_API_KEY'])\")",
      'cat > .env <<ENVEOF',
      'OPENAI_API_KEY=${OPENAI_KEY}',
      'LANGCHAIN_API_KEY=${LANGCHAIN_KEY}',
      `DOMAIN_NAME=${fqdn}`,
      'MYSQL_ROOT_PASSWORD=$(openssl rand -base64 24)',
      'OE_PASS=$(openssl rand -base64 16)',
      'ENVEOF',
      'chown ec2-user:ec2-user .env',
      'chmod 600 .env',
      '',
      '# Start services',
      'docker compose up -d',
      '',
      '# Seed sample patient data in background',
      `SAMPLE_PATIENT_COUNT=${CONFIG.samplePatientCount}`,
      'if [ "$SAMPLE_PATIENT_COUNT" -gt 0 ]; then',
      '  nohup bash -c \'',
      '    cd /home/ec2-user/app/deploy',
      '    for i in $(seq 1 30); do',
      '      if docker compose exec -T openemr curl -sf --insecure https://localhost/apis/default/fhir/metadata > /dev/null 2>&1; then',
      '        break',
      '      fi',
      '      echo "[$(date)] Waiting for OpenEMR... (attempt $i/30)"',
      '      sleep 10',
      '    done',
      '    bash seed_patients.sh --count $SAMPLE_PATIENT_COUNT --compose-dir /home/ec2-user/app/deploy',
      '  \' >> /home/ec2-user/app/deploy/seed_patients.log 2>&1 &',
      'fi',
    );

    // ---------------------------------------------------------------
    // EC2 instance
    // ---------------------------------------------------------------
    const instance = new ec2.Instance(this, 'OpenemrInstance', {
      vpc: props.vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
      instanceType: new ec2.InstanceType(CONFIG.instanceType),
      machineImage: ami,
      securityGroup: props.ec2Sg,
      role,
      userData,
      keyPair,
      blockDevices: [
        {
          deviceName: '/dev/xvda',
          volume: ec2.BlockDeviceVolume.ebs(CONFIG.volumeSize, {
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
    const openemrTg = new elbv2.ApplicationTargetGroup(this, 'OpenemrTg', {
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
    const aiAgentTg = new elbv2.ApplicationTargetGroup(this, 'AiAgentTg', {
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
      recordName: CONFIG.appSubdomain,
      target: route53.RecordTarget.fromAlias(
        new targets.LoadBalancerTarget(alb)
      ),
    });

    // ---------------------------------------------------------------
    // Outputs
    // ---------------------------------------------------------------
    new cdk.CfnOutput(this, 'AlbDnsName', {
      value: alb.loadBalancerDnsName,
      exportName: `${CONFIG.projectName}-alb-dns`,
    });

    new cdk.CfnOutput(this, 'AppUrl', {
      value: `https://${fqdn}`,
      exportName: `${CONFIG.projectName}-app-url`,
    });

    new cdk.CfnOutput(this, 'InstanceId', {
      value: instance.instanceId,
      exportName: `${CONFIG.projectName}-instance-id`,
    });

    new cdk.CfnOutput(this, 'PublicIp', {
      value: instance.instancePublicIp,
      exportName: `${CONFIG.projectName}-public-ip`,
    });

    new cdk.CfnOutput(this, 'SecretsArn', {
      value: secrets.secretArn,
      exportName: `${CONFIG.projectName}-secrets-arn`,
    });
  }
}
