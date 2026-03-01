import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as ecs from 'aws-cdk-lib/aws-ecs';
import * as efs from 'aws-cdk-lib/aws-efs';
import * as elbv2 from 'aws-cdk-lib/aws-elasticloadbalancingv2';
import * as acm from 'aws-cdk-lib/aws-certificatemanager';
import * as route53 from 'aws-cdk-lib/aws-route53';
import * as route53Targets from 'aws-cdk-lib/aws-route53-targets';
import * as secretsmanager from 'aws-cdk-lib/aws-secretsmanager';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as ecr_assets from 'aws-cdk-lib/aws-ecr-assets';
import { Construct } from 'constructs';
import * as path from 'path';

const DOMAIN_NAME = 'pakhunchan.com';
const APP_SUBDOMAIN = 'openemr-ecs';
const HOSTED_ZONE_ID = 'Z0255377ZXTWG9Y34QQT';

export class EcsStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    // --- Context parameters ---
    const rdsSecretArn = this.node.tryGetContext('rdsSecretArn');
    if (!rdsSecretArn) {
      throw new Error(
        'Context variable "rdsSecretArn" is required.\n' +
        'Get it from: aws cloudformation describe-stacks --stack-name OpenemrRdsStack --query "Stacks[0].Outputs[?OutputKey==\'SecretArn\'].OutputValue" --output text\n' +
        'Then pass: cdk deploy -c rdsSecretArn=arn:aws:secretsmanager:...'
      );
    }

    const openaiApiKey = this.node.tryGetContext('openaiApiKey');
    const langchainApiKey = this.node.tryGetContext('langchainApiKey');
    const openemrClientId = this.node.tryGetContext('openemrClientId');
    const openemrClientSecret = this.node.tryGetContext('openemrClientSecret');
    if (!openaiApiKey || !langchainApiKey || !openemrClientId || !openemrClientSecret) {
      throw new Error(
        'Context variables "openaiApiKey", "langchainApiKey", "openemrClientId", and "openemrClientSecret" are required.\n' +
        'Pass: cdk deploy -c openaiApiKey=sk-... -c langchainApiKey=ls-... -c openemrClientId=... -c openemrClientSecret=...'
      );
    }

    // --- VPC (same one as RDS, from OpenemrNetworkStack) ---
    const vpc = ec2.Vpc.fromLookup(this, 'Vpc', {
      vpcId: 'vpc-016aac8144efa73a1',
    });

    // --- Import RDS secret ---
    const rdsSecret = secretsmanager.Secret.fromSecretCompleteArn(
      this, 'RdsSecret', rdsSecretArn
    );

    // --- Security Groups ---
    const albSg = new ec2.SecurityGroup(this, 'AlbSg', {
      vpc,
      description: 'ALB for OpenEMR ECS',
      allowAllOutbound: true,
    });
    albSg.addIngressRule(ec2.Peer.anyIpv4(), ec2.Port.tcp(443), 'HTTPS');
    albSg.addIngressRule(ec2.Peer.anyIpv4(), ec2.Port.tcp(80), 'HTTP redirect');

    const ecsSg = new ec2.SecurityGroup(this, 'EcsSg', {
      vpc,
      description: 'ECS tasks for OpenEMR',
      allowAllOutbound: true,
    });
    ecsSg.addIngressRule(albSg, ec2.Port.tcp(80), 'HTTP from ALB');
    ecsSg.addIngressRule(albSg, ec2.Port.tcp(443), 'HTTPS from ALB');

    const efsSg = new ec2.SecurityGroup(this, 'EfsSg', {
      vpc,
      description: 'EFS for OpenEMR sites',
      allowAllOutbound: false,
    });
    efsSg.addIngressRule(ecsSg, ec2.Port.tcp(2049), 'NFS from ECS');

    // --- EFS (persistent storage for sites/ directory) ---
    const fileSystem = new efs.FileSystem(this, 'OpenemrEfs', {
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
      securityGroup: efsSg,
      performanceMode: efs.PerformanceMode.GENERAL_PURPOSE,
      lifecyclePolicy: efs.LifecyclePolicy.AFTER_30_DAYS,
      removalPolicy: cdk.RemovalPolicy.RETAIN,
      encrypted: true,
    });

    const accessPoint = fileSystem.addAccessPoint('SitesAccessPoint', {
      path: '/openemr-sites',
      createAcl: { ownerUid: '0', ownerGid: '0', permissions: '755' },
      posixUser: { uid: '0', gid: '0' },
    });

    // --- ACM Certificate ---
    const hostedZone = route53.HostedZone.fromHostedZoneAttributes(this, 'HostedZone', {
      hostedZoneId: HOSTED_ZONE_ID,
      zoneName: DOMAIN_NAME,
    });

    const certificate = new acm.Certificate(this, 'Certificate', {
      domainName: `${APP_SUBDOMAIN}.${DOMAIN_NAME}`,
      validation: acm.CertificateValidation.fromDns(hostedZone),
    });

    // --- ALB ---
    const alb = new elbv2.ApplicationLoadBalancer(this, 'Alb', {
      vpc,
      internetFacing: true,
      securityGroup: albSg,
    });

    const httpsListener = alb.addListener('HttpsListener', {
      port: 443,
      certificates: [certificate],
    });

    alb.addListener('HttpListener', {
      port: 80,
      defaultAction: elbv2.ListenerAction.redirect({
        protocol: 'HTTPS',
        port: '443',
        permanent: true,
      }),
    });

    // --- AI Agent API keys (stored in Secrets Manager) ---
    const aiAgentSecret = new secretsmanager.Secret(this, 'AiAgentApiKeys', {
      description: 'API keys for the AI agent service',
      secretObjectValue: {
        OPENAI_API_KEY: cdk.SecretValue.unsafePlainText(openaiApiKey),
        LANGCHAIN_API_KEY: cdk.SecretValue.unsafePlainText(langchainApiKey),
        OPENEMR_CLIENT_ID: cdk.SecretValue.unsafePlainText(openemrClientId),
        OPENEMR_CLIENT_SECRET: cdk.SecretValue.unsafePlainText(openemrClientSecret),
      },
    });

    // --- ECS Cluster + Task Definition ---
    const cluster = new ecs.Cluster(this, 'Cluster', { vpc });

    const taskDef = new ecs.FargateTaskDefinition(this, 'TaskDef', {
      cpu: 1024,
      memoryLimitMiB: 2048,
    });

    taskDef.addVolume({
      name: 'openemr-sites',
      efsVolumeConfiguration: {
        fileSystemId: fileSystem.fileSystemId,
        transitEncryption: 'ENABLED',
        authorizationConfig: {
          accessPointId: accessPoint.accessPointId,
          iam: 'ENABLED',
        },
      },
    });

    // Grant EFS access to task role (required for IAM-authorized mounts)
    taskDef.taskRole.addToPrincipalPolicy(new iam.PolicyStatement({
      actions: [
        'elasticfilesystem:ClientMount',
        'elasticfilesystem:ClientWrite',
        'elasticfilesystem:ClientRootAccess',
      ],
      resources: [fileSystem.fileSystemArn],
    }));

    // EFS is mounted at /mnt/efs (NOT at sites/) to avoid hiding the image's
    // built-in site files. A wrapper script:
    //   1. Seeds EFS from the image on first boot
    //   2. Generates sqlconf.php with DB credentials ($config=1 skips auto_configure,
    //      which hardcodes MySQL user 'root' — our RDS uses 'admin')
    //   3. Symlinks sites/default → EFS for persistence
    //   4. Runs the original entrypoint
    const initScript = [
      // First boot: copy image's sites/ to EFS
      'if [ ! -d /mnt/efs/default ]; then cp -a sites/. /mnt/efs/; fi',
      // Generate sqlconf.php via PHP (handles password escaping safely)
      "cat > /tmp/gen_sqlconf.php << 'PHPEOF'",
      '<?php',
      "$h = getenv('MYSQL_HOST');",
      "$u = getenv('MYSQL_USER');",
      "$p = addcslashes(getenv('MYSQL_PASS'), \"'\\\\\");",
      "$d = getenv('MYSQL_DATABASE');",
      "$pt = getenv('MYSQL_PORT');",
      '$c = "<?php\\n";',
      '$c .= "global \\$disable_utf8_flag;\\n";',
      '$c .= "\\$disable_utf8_flag = false;\\n";',
      "$c .= \"\\$host   = '$h';\\n\";",
      "$c .= \"\\$port   = '$pt';\\n\";",
      "$c .= \"\\$login  = '$u';\\n\";",
      "$c .= \"\\$pass   = '$p';\\n\";",
      "$c .= \"\\$dbase  = '$d';\\n\";",
      '$c .= "\\$db_encoding = \'utf8mb4\';\\n";',
      '$c .= "\\$sqlconf = [];\\n";',
      '$c .= "global \\$sqlconf;\\n";',
      '$c .= "\\$sqlconf[\\"host\\"]= \\$host;\\n";',
      '$c .= "\\$sqlconf[\\"port\\"] = \\$port;\\n";',
      '$c .= "\\$sqlconf[\\"login\\"] = \\$login;\\n";',
      '$c .= "\\$sqlconf[\\"pass\\"] = \\$pass;\\n";',
      '$c .= "\\$sqlconf[\\"dbase\\"] = \\$dbase;\\n";',
      '$c .= "\\$sqlconf[\\"db_encoding\\"] = \\$db_encoding;\\n";',
      '$c .= "\\$config = 1;\\n";',
      "file_put_contents('/mnt/efs/default/sqlconf.php', $c);",
      "echo 'Generated sqlconf.php for host ' . $h . \"\\n\";",
      'PHPEOF',
      'php /tmp/gen_sqlconf.php',
      // Symlink sites/default → EFS so all writes persist
      'rm -rf sites/default && ln -s /mnt/efs/default sites/default',
      // Run original entrypoint
      'exec ./openemr.sh',
    ].join('\n');

    const container = taskDef.addContainer('OpenemrContainer', {
      image: ecs.ContainerImage.fromAsset(path.join(__dirname, '..', '..'), {
        file: 'infra-ecs/Dockerfile',
        platform: ecr_assets.Platform.LINUX_AMD64,
        exclude: [
          'infra-ecs/cdk.out',
          'infra-ecs/node_modules',
          'infra-rds/cdk.out',
          'infra-rds/node_modules',
          'deploy/infra/cdk.out',
          'deploy/infra/node_modules',
          'openemr',
          'misc',
          '.git',
        ],
      }),
      logging: ecs.LogDrivers.awsLogs({ streamPrefix: 'openemr' }),
      entryPoint: ['/bin/sh', '-c'],
      command: [initScript],
      portMappings: [
        { containerPort: 80, protocol: ecs.Protocol.TCP },
        { containerPort: 443, protocol: ecs.Protocol.TCP },
      ],
      environment: {
        MYSQL_DATABASE: 'openemr',
        MYSQL_PORT: '3306',
      },
      secrets: {
        MYSQL_ROOT_PASS: ecs.Secret.fromSecretsManager(rdsSecret, 'password'),
        MYSQL_PASS: ecs.Secret.fromSecretsManager(rdsSecret, 'password'),
        MYSQL_USER: ecs.Secret.fromSecretsManager(rdsSecret, 'username'),
        MYSQL_HOST: ecs.Secret.fromSecretsManager(rdsSecret, 'host'),
      },
    });

    container.addMountPoints({
      sourceVolume: 'openemr-sites',
      containerPath: '/mnt/efs',
      readOnly: false,
    });

    // --- AI Agent sidecar container ---
    taskDef.addContainer('AiAgentContainer', {
      image: ecs.ContainerImage.fromAsset(path.join(__dirname, '..', '..', 'ai-agent'), {
        platform: ecr_assets.Platform.LINUX_AMD64,
      }),
      logging: ecs.LogDrivers.awsLogs({ streamPrefix: 'ai-agent' }),
      essential: false,
      portMappings: [
        { containerPort: 8000, protocol: ecs.Protocol.TCP },
      ],
      environment: {
        OPENEMR_FHIR_URL: 'https://localhost:443/apis/default/fhir',
        OPENEMR_TOKEN_URL: 'https://localhost:443/oauth2/default/token',
        OPENEMR_PASSWORD: 'pass',
        LANGCHAIN_TRACING_V2: 'true',
        LANGCHAIN_PROJECT: 'OpenEMR',
      },
      secrets: {
        OPENAI_API_KEY: ecs.Secret.fromSecretsManager(aiAgentSecret, 'OPENAI_API_KEY'),
        LANGCHAIN_API_KEY: ecs.Secret.fromSecretsManager(aiAgentSecret, 'LANGCHAIN_API_KEY'),
        OPENEMR_CLIENT_ID: ecs.Secret.fromSecretsManager(aiAgentSecret, 'OPENEMR_CLIENT_ID'),
        OPENEMR_CLIENT_SECRET: ecs.Secret.fromSecretsManager(aiAgentSecret, 'OPENEMR_CLIENT_SECRET'),
      },
    });

    // --- ECS Service ---
    const service = new ecs.FargateService(this, 'Service', {
      cluster,
      taskDefinition: taskDef,
      desiredCount: 1,
      assignPublicIp: true,
      securityGroups: [ecsSg],
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
      healthCheckGracePeriod: cdk.Duration.seconds(300),
      minHealthyPercent: 0,
      enableExecuteCommand: true,
    });

    httpsListener.addTargets('EcsTarget', {
      port: 80,
      targets: [service],
      healthCheck: {
        path: '/',
        interval: cdk.Duration.seconds(60),
        timeout: cdk.Duration.seconds(30),
        healthyThresholdCount: 2,
        unhealthyThresholdCount: 5,
        healthyHttpCodes: '200-399',
      },
    });

    // --- Route53 A record → ALB ---
    new route53.ARecord(this, 'AliasRecord', {
      zone: hostedZone,
      recordName: APP_SUBDOMAIN,
      target: route53.RecordTarget.fromAlias(
        new route53Targets.LoadBalancerTarget(alb)
      ),
    });

    // --- Outputs ---
    new cdk.CfnOutput(this, 'AlbDnsName', {
      value: alb.loadBalancerDnsName,
      description: 'ALB DNS name',
    });

    new cdk.CfnOutput(this, 'ClusterName', {
      value: cluster.clusterName,
      description: 'ECS cluster name',
    });

    new cdk.CfnOutput(this, 'ServiceName', {
      value: service.serviceName,
      description: 'ECS service name',
    });

    new cdk.CfnOutput(this, 'EfsId', {
      value: fileSystem.fileSystemId,
      description: 'EFS filesystem ID',
    });

    new cdk.CfnOutput(this, 'AppUrl', {
      value: `https://${APP_SUBDOMAIN}.${DOMAIN_NAME}`,
      description: 'Application URL',
    });
  }
}
