import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import { Construct } from 'constructs';
import { CONFIG } from './config';

export interface NetworkStackProps extends cdk.StackProps {
  projectName?: string;
}

export class NetworkStack extends cdk.Stack {
  public readonly vpc: ec2.Vpc;
  public readonly albSg: ec2.SecurityGroup;
  public readonly ec2Sg: ec2.SecurityGroup;

  constructor(scope: Construct, id: string, props?: NetworkStackProps) {
    super(scope, id, props);

    const projectName = props?.projectName ?? CONFIG.projectName;

    // VPC with public subnets only (no NAT gateway — saves ~$32/month)
    this.vpc = new ec2.Vpc(this, 'OpenemrVpc', {
      maxAzs: 2,
      natGateways: 0,
      subnetConfiguration: [
        {
          name: 'Public',
          subnetType: ec2.SubnetType.PUBLIC,
          cidrMask: 24,
        },
      ],
    });

    // ALB Security Group — allows inbound HTTP/HTTPS from internet
    this.albSg = new ec2.SecurityGroup(this, 'AlbSg', {
      vpc: this.vpc,
      description: 'Security group for Application Load Balancer',
      allowAllOutbound: true,
    });

    this.albSg.addIngressRule(
      ec2.Peer.anyIpv4(),
      ec2.Port.tcp(443),
      'HTTPS from internet'
    );

    this.albSg.addIngressRule(
      ec2.Peer.anyIpv4(),
      ec2.Port.tcp(80),
      'HTTP from internet (for redirect)'
    );

    // EC2 Security Group — allows inbound from ALB + SSH
    this.ec2Sg = new ec2.SecurityGroup(this, 'Ec2Sg', {
      vpc: this.vpc,
      description: 'Security group for EC2 instance',
      allowAllOutbound: true,
    });

    this.ec2Sg.addIngressRule(
      this.albSg,
      ec2.Port.tcp(80),
      'HTTP from ALB (OpenEMR)'
    );

    this.ec2Sg.addIngressRule(
      this.albSg,
      ec2.Port.tcp(443),
      'HTTPS from ALB (OpenEMR)'
    );

    this.ec2Sg.addIngressRule(
      this.albSg,
      ec2.Port.tcp(8000),
      'AI agent from ALB'
    );

    this.ec2Sg.addIngressRule(
      ec2.Peer.anyIpv4(),
      ec2.Port.tcp(22),
      'SSH access'
    );

    // Outputs
    new cdk.CfnOutput(this, 'VpcId', {
      value: this.vpc.vpcId,
      exportName: `${projectName}-vpc-id`,
    });
  }
}
