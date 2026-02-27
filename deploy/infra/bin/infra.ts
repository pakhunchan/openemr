#!/usr/bin/env node
import 'source-map-support/register';
import * as cdk from 'aws-cdk-lib';
import { NetworkStack } from '../lib/network-stack';
import { AppStack } from '../lib/app-stack';
import { AppStackV2 } from '../lib/app-stack-v2';
import { CONFIG, CONFIG_V2 } from '../lib/config';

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

// V2 Network Stack — separate VPC for V2 deployment
const networkStackV2 = new NetworkStack(app, 'OpenemrV2NetworkStack', {
  env,
  projectName: CONFIG_V2.projectName,
});

// V2 App Stack — OpenEMR with AI Assistant module
const appStackV2 = new AppStackV2(app, 'OpenemrV2AppStack', {
  env,
  vpc: networkStackV2.vpc,
  albSg: networkStackV2.albSg,
  ec2Sg: networkStackV2.ec2Sg,
});
appStackV2.addDependency(networkStackV2);

// Tags
cdk.Tags.of(app).add('Project', CONFIG.projectName);
cdk.Tags.of(app).add('ManagedBy', 'CDK');

app.synth();
