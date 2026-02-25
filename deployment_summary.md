# AWS Deployment Summary

## What Was Deployed

OpenEMR + AI Agent deployed to AWS as a single EC2 instance running Docker Compose, fronted by an Application Load Balancer with HTTPS.

**Live URL:** https://openemr.pakhunchan.com

## Architecture

```
                         Internet
                            |
                     Route53 A Record
                  openemr.pakhunchan.com
                            |
                   +--------v--------+
                   |       ALB       |   ACM cert (auto-validated via DNS)
                   | HTTPS :443      |
                   +---+--------+----+
                       |        |
              /api/*   |        |  /* (default)
                       |        |
                  +----v--+ +---v------+
                  | :8000 | |   :443   |
                  +----+--+ +---+------+
                       |        |
            +----------v--------v-----------+
            |        EC2 (t3.medium)        |   Amazon Linux 2023
            |        35.89.121.172          |   30GB gp3, us-west-2
            |                               |
            |   Docker Compose              |
            |   +-------------------------+ |
            |   | mysql (MariaDB 11.8)    | |   internal only
            |   +-------------------------+ |
            |   | openemr (7.0.4)         | |   ports 80, 443
            |   +-------------------------+ |
            |   | ai-agent (FastAPI)      | |   port 8000
            |   +-------------------------+ |
            +-------------------------------+
```

**Routing:** The ALB routes `/api/*` to the AI agent (port 8000) and everything else to OpenEMR (port 443). No conflict because OpenEMR uses `/apis/` (plural).

## AWS Resources

| Resource | Details |
|----------|---------|
| EC2 Instance | `i-0c1200e77873c029a`, t3.medium, Amazon Linux 2023 |
| Public IP | 35.89.121.172 |
| ALB | `Openem-Opene-DMn5myzHvGeQ-1680476674.us-west-2.elb.amazonaws.com` |
| ACM Certificate | `openemr.pakhunchan.com`, DNS-validated via Route53 |
| Route53 A Record | `openemr.pakhunchan.com` -> ALB alias |
| Secrets Manager | `arn:aws:secretsmanager:us-west-2:044251533722:secret:openemr/api-keys-tDCH5F` |
| VPC | 2 AZs, public subnets only (no NAT gateway) |
| Key Pair | `openemr-key` (SSM Parameter Store), local copy at `/tmp/openemr-key.pem` |

## CDK Stacks

Two CloudFormation stacks in `us-west-2`, managed by CDK from `deploy/infra/`:

1. **openemr-network** — VPC, subnets, security groups (ALB SG: 80+443 from internet; EC2 SG: 80, 443, 8000 from ALB + SSH from anywhere)
2. **openemr-app** — EC2 instance, ALB, ACM cert, Route53 record, Secrets Manager, IAM role

## SSH Access

```bash
ssh -i /tmp/openemr-key.pem ec2-user@35.89.121.172
```

## What Happened Step by Step

1. **Dockerized the AI agent** — Created `ai-agent/Dockerfile` (Python 3.13, uvicorn)
2. **Made auth env-driven** — `ai-agent/app/auth.py` now reads `OPENEMR_TOKEN_URL` and `OPENEMR_ENV_FILE` from environment so the agent can reach OpenEMR via Docker networking (`https://openemr:443`)
3. **Created production Docker Compose** — `deploy/docker-compose.yml` with mysql, openemr (7.0.4), and ai-agent. OpenEMR APIs enabled via `OPENEMR_SETTING_*` env vars
4. **Created OAuth2 bootstrap script** — `deploy/bootstrap_tokens.py` registers an OAuth2 client, enables it in the DB, runs Playwright for the auth-code flow, and writes tokens to `.env.local`
5. **Built CDK infrastructure** — Initially 3 stacks (network, ALB, EC2) but merged ALB+EC2 into one `AppStack` to avoid a cyclic dependency
6. **Deployed via CDK** — `npx cdk bootstrap && npx cdk deploy --all` created all AWS resources
7. **Copied files to EC2 via rsync** — The user data script clones from GitHub, but since we don't push there, we rsync'd `deploy/` and `ai-agent/` directly
8. **Started services** — `docker compose up -d` on EC2. Had to install Docker Buildx manually (required by Compose v5)
9. **Fixed health check** — Production image doesn't have `/meta/health/readyz`; switched to `/apis/default/fhir/metadata`
10. **Fixed auth for missing env file** — ai-agent crashed on startup because `/data/.env.local` didn't exist yet; added graceful handling
11. **Bootstrapped OAuth2** — Registered client with read+write scopes, ran Playwright auth flow, wrote tokens to ai-agent's Docker volume
12. **Loaded sample data** — Used OpenEMR's Synthea/CCDA import approach (`import_ccda.php`) to generate and import 100 random patients with full clinical records (conditions, medications, allergies, encounters)

## Current State

- **103 patients** in the system (3 manually created + 100 from Synthea)
- AI agent responds to chat queries: `curl -X POST https://openemr.pakhunchan.com/api/chat -H "Content-Type: application/json" -d '{"message": "What medications is this patient on?", "patient_id": "<uuid>"}'`
- Health endpoints: `https://openemr.pakhunchan.com/api/health` (agent), `https://openemr.pakhunchan.com/apis/default/fhir/metadata` (OpenEMR)

## Issues Encountered and Fixed

| Issue | Root Cause | Fix |
|-------|-----------|-----|
| CDK cyclic dependency | ALB target groups referenced EC2 in a separate stack | Merged ALB + EC2 into single `AppStack` |
| ESM module resolution | `ts-node --esm` couldn't resolve `.js` imports | Removed `--esm` flag, removed `.js` extensions |
| Health check 404 | `/meta/health/readyz` not in production image | Switched to `/apis/default/fhir/metadata` |
| ai-agent crash on boot | `FileNotFoundError: /data/.env.local` | Added `if not path.exists(): return env` |
| OE_PASS login failure | Random password had special chars breaking login | Reset admin password to `pass` via DB |
| FHIR 401 on writes | First OAuth2 client only had read scopes | Re-registered with write scopes |
| FHIR Patient 400 | Missing `"use": "official"` in name | Fixed in `load_test_data.py` |
| Conditions/meds 404 | FHIR API doesn't support create for these types | Switched to Synthea/CCDA import |

## Key Files

```
deploy/
  docker-compose.yml        # Production 3-service stack
  bootstrap_tokens.py       # OAuth2 client registration + token flow
  load_test_data.py         # FHIR patient seeding (limited)
  .env.example              # Env var template
  infra/
    bin/infra.ts            # CDK entry point
    lib/
      config.ts             # Domain, instance type, etc.
      network-stack.ts      # VPC + security groups
      app-stack.ts          # EC2 + ALB + ACM + Route53 + Secrets

ai-agent/
  Dockerfile                # Python 3.13 + uvicorn
  .dockerignore
  app/auth.py               # Token management (env-driven)
```
