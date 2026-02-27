#!/usr/bin/env node
import 'source-map-support/register';
import * as cdk from 'aws-cdk-lib';
import { EcsStack } from '../lib/ecs-stack';

const app = new cdk.App();

const env = {
  account: process.env.CDK_DEFAULT_ACCOUNT,
  region: process.env.CDK_DEFAULT_REGION || 'us-west-2',
};

new EcsStack(app, 'OpenemrEcsStack', { env });

cdk.Tags.of(app).add('Project', 'openemr');
cdk.Tags.of(app).add('ManagedBy', 'CDK');

app.synth();
