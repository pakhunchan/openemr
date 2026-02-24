#!/usr/bin/env node
import 'source-map-support/register';
import * as cdk from 'aws-cdk-lib';
import { NetworkStack } from '../lib/network-stack';
import { AppStack } from '../lib/app-stack';
import { CONFIG } from '../lib/config';

const app = new cdk.App();

const env = {
  account: process.env.CDK_DEFAULT_ACCOUNT,
  region: process.env.CDK_DEFAULT_REGION || 'us-west-2',
};

// Network Stack — VPC, subnets, security groups
const networkStack = new NetworkStack(app, 'OpenemrNetworkStack', { env });

// App Stack — ALB + ACM + Route53 + EC2 + Secrets
const appStack = new AppStack(app, 'OpenemrAppStack', {
  env,
  vpc: networkStack.vpc,
  albSg: networkStack.albSg,
  ec2Sg: networkStack.ec2Sg,
});

appStack.addDependency(networkStack);

// Tags
cdk.Tags.of(app).add('Project', CONFIG.projectName);
cdk.Tags.of(app).add('ManagedBy', 'CDK');

app.synth();
