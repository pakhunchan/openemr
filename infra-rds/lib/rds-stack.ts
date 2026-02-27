import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as rds from 'aws-cdk-lib/aws-rds';
import { Construct } from 'constructs';

export class RdsStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props?: cdk.StackProps) {
    super(scope, id, props);

    // Look up existing VPC by tag (deployed by NetworkStack)
    const vpc = ec2.Vpc.fromLookup(this, 'Vpc', {
      tags: { Project: 'openemr' },
    });

    // Security group for RDS — allow MariaDB from anywhere (publicly accessible)
    const rdsSg = new ec2.SecurityGroup(this, 'RdsSg', {
      vpc,
      description: 'Security group for OpenEMR RDS MariaDB',
      allowAllOutbound: true,
    });

    rdsSg.addIngressRule(
      ec2.Peer.anyIpv4(),
      ec2.Port.tcp(3306),
      'MariaDB access'
    );

    // RDS MariaDB instance
    const dbInstance = new rds.DatabaseInstance(this, 'OpenemrDb', {
      engine: rds.DatabaseInstanceEngine.mariaDb({
        version: rds.MariaDbEngineVersion.of('11.8.6', '11.8'),
      }),
      instanceType: ec2.InstanceType.of(ec2.InstanceClass.T3, ec2.InstanceSize.MICRO),
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PUBLIC },
      publiclyAccessible: true,
      securityGroups: [rdsSg],
      allocatedStorage: 20,
      storageType: rds.StorageType.GP3,
      multiAz: false,
      backupRetention: cdk.Duration.days(7),
      deletionProtection: false,
      removalPolicy: cdk.RemovalPolicy.SNAPSHOT,
      credentials: rds.Credentials.fromGeneratedSecret('admin'),
      databaseName: 'openemr',
    });

    // Outputs
    new cdk.CfnOutput(this, 'RdsEndpoint', {
      value: dbInstance.dbInstanceEndpointAddress,
      description: 'RDS instance endpoint hostname',
    });

    new cdk.CfnOutput(this, 'RdsPort', {
      value: dbInstance.dbInstanceEndpointPort,
      description: 'RDS instance port',
    });

    new cdk.CfnOutput(this, 'SecretArn', {
      value: dbInstance.secret!.secretArn,
      description: 'Secrets Manager ARN for DB credentials',
    });

    new cdk.CfnOutput(this, 'SecurityGroupId', {
      value: rdsSg.securityGroupId,
      description: 'RDS security group ID',
    });
  }
}
