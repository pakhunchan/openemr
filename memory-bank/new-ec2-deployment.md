# New EC2 Deployment Guide

How to provision a fresh OpenEMR + AI Agent deployment on AWS EC2 from scratch. For patching an existing server, see [ec2-deployment.md](ec2-deployment.md).

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Prerequisites](#prerequisites)
3. [Step 1: Configuration](#step-1-configuration)
4. [Step 2: Deploy Infrastructure with CDK](#step-2-deploy-infrastructure-with-cdk)
5. [Step 3: Set API Keys in Secrets Manager](#step-3-set-api-keys-in-secrets-manager)
6. [Step 4: Retrieve SSH Key](#step-4-retrieve-ssh-key)
7. [Step 5: Monitor Bootstrap](#step-5-monitor-bootstrap)
8. [Step 6: Seed Patient Data (Optional)](#step-6-seed-patient-data-optional)
9. [Step 7: Verify End-to-End](#step-7-verify-end-to-end)
10. [Post-Deploy: Token Refresh](#post-deploy-token-refresh)
11. [Tearing Down](#tearing-down)
12. [Troubleshooting](#troubleshooting)
13. [Architecture Details](#architecture-details)
14. [Reference: All Environment Variables](#reference-all-environment-variables)

---

## Architecture Overview

```
Internet
   │
   ▼
┌─────────────────────────────────────────────────────┐
│  ALB (HTTPS termination, ACM cert)                  │
│  ┌──────────────────┐  ┌─────────────────────────┐  │
│  │ /api/*  → :8000  │  │ everything else → :443  │  │
│  └──────────────────┘  └─────────────────────────┘  │
└─────────────────────────────────────────────────────┘
   │
   ▼
┌─────────────────────────────────────────────────────┐
│  EC2 (t3.medium, Amazon Linux 2023)                 │
│                                                     │
│  ┌─────────┐  ┌───────────┐  ┌──────────────────┐  │
│  │ MariaDB │  │ OpenEMR   │  │ AI Agent         │  │
│  │  :3306  │  │  :80/:443 │  │  :8000           │  │
│  │         │  │           │  │  (FastAPI +       │  │
│  │         │  │  FHIR API │◄─│   LangGraph +    │  │
│  │         │◄─│           │  │   GPT-4.1-nano)  │  │
│  └─────────┘  └───────────┘  └──────────────────┘  │
│                                                     │
│  Docker Compose manages all three containers.       │
│  AI module is bind-mounted from host filesystem.    │
└─────────────────────────────────────────────────────┘
```

**Services:**
- **MariaDB 11.8** — Database for OpenEMR
- **OpenEMR 7.0.4** — EHR application with FHIR API
- **AI Agent** — Python FastAPI service (LangGraph + OpenAI GPT-4.1-nano)

**External dependencies:** OpenAI API, RxNorm API (`rxnav.nlm.nih.gov`), OpenFDA API (`api.fda.gov`), LangSmith (optional tracing)

---

## Prerequisites

### Local tools required

```bash
# AWS CDK
npm install -g aws-cdk

# AWS CLI (authenticated with appropriate permissions)
aws sts get-caller-identity  # verify auth

# Node.js (for CDK)
node --version  # 18+
```

### AWS permissions needed

- EC2: create instances, key pairs, security groups
- VPC: create VPCs, subnets, internet gateways
- ELB: create ALBs, target groups, listeners
- ACM: create certificates
- Route53: create/modify records
- Secrets Manager: create/update secrets
- IAM: create roles, instance profiles
- SSM: read parameters (for SSH key retrieval)
- CloudFormation: full access

### DNS requirement

You need a Route53 hosted zone for your domain. The CDK stack creates an ACM certificate with DNS validation — it must be able to add CNAME records to the hosted zone.

---

## Step 1: Configuration

Edit `deploy/infra/lib/config.ts`:

```typescript
export const CONFIG_V2 = {
  projectName: 'openemr-v2',             // Resource naming prefix
  domainName: 'yourdomain.com',          // Route53 hosted zone domain
  appSubdomain: 'openemr-v2',            // → openemr-v2.yourdomain.com
  hostedZoneId: 'ZXXXXXXXXXXXXXXXXX',    // Your Route53 hosted zone ID
  instanceType: 't3.medium',             // 2 vCPU, 4 GB RAM (minimum recommended)
  volumeSize: 30,                        // GB, gp3 encrypted EBS
  githubRepo: 'your-org/OpenEMR',        // Repo to clone on EC2
  samplePatientCount: 100,               // (informational only — not used in V2 user data)
};
```

**Required changes for a new deployment:**
| Field | What to change | Example |
|-------|---------------|---------|
| `domainName` | Your Route53 hosted zone | `example.com` |
| `appSubdomain` | Subdomain for the app | `ehr` → `ehr.example.com` |
| `hostedZoneId` | Your hosted zone ID | `Z0255377ZXTWG9Y34QQT` |
| `githubRepo` | Your GitHub repo (must be public or use deploy key) | `myorg/OpenEMR` |

**Optional changes:**
| Field | Default | Notes |
|-------|---------|-------|
| `instanceType` | `t3.medium` | `t3.small` works for testing; `t3.large` for heavier use |
| `volumeSize` | `30` GB | Increase if expecting many patients or large CCDA imports |
| `projectName` | `openemr-v2` | Change if deploying multiple environments |

### Region

The deployment region is set in `deploy/infra/bin/infra.ts`:

```typescript
const env = {
  account: process.env.CDK_DEFAULT_ACCOUNT,
  region: process.env.CDK_DEFAULT_REGION || 'us-west-2',
};
```

Override with `CDK_DEFAULT_REGION=us-east-1` or change the default.

---

## Step 2: Deploy Infrastructure with CDK

```bash
cd deploy/infra

# Install CDK dependencies
npm install

# Preview what will be created
cdk diff OpenemrV2NetworkStack OpenemrV2AppStack

# Deploy (network first, then app)
cdk deploy OpenemrV2NetworkStack OpenemrV2AppStack
```

CDK will prompt for approval before creating IAM roles and security groups. Type `y` to confirm.

**What gets created:**
- VPC with 2 public subnets (no NAT gateway)
- ALB with HTTPS listener + ACM certificate
- EC2 instance with user data bootstrap
- Secrets Manager secret (placeholder values)
- Route53 A record pointing to ALB
- Security groups for ALB and EC2

**Deployment takes ~5 minutes.** The ACM certificate DNS validation is the bottleneck.

After completion, CDK prints outputs:

```
Outputs:
OpenemrV2AppStack.AlbDnsName = openemr-v2-alb-XXXXXXXX.us-west-2.elb.amazonaws.com
OpenemrV2AppStack.AppUrl = https://openemr-v2.yourdomain.com
OpenemrV2AppStack.InstanceId = i-0xxxxxxxxxxxxxxxxxx
OpenemrV2AppStack.PublicIp = x.x.x.x
OpenemrV2AppStack.SecretsArn = arn:aws:secretsmanager:...
```

Save these values — you'll need the instance ID, IP, and secrets ARN.

---

## Step 3: Set API Keys in Secrets Manager

The CDK stack creates the secret with `REPLACE_ME` placeholder values. You **must** update them before the AI agent will work.

```bash
aws secretsmanager update-secret \
  --secret-id "openemr-v2/api-keys" \
  --region us-west-2 \
  --secret-string '{"OPENAI_API_KEY":"sk-proj-...","LANGCHAIN_API_KEY":"lsv2_pt_..."}'
```

**Timing matters:** The EC2 user data reads this secret during boot. If you update it after the instance has already booted, the `.env` file on the instance will have `REPLACE_ME` values. In that case, SSH in and either:
- Update `.env` manually and restart containers, or
- Terminate the instance and let CloudFormation recreate it (see [Troubleshooting](#troubleshooting))

**Recommended:** Update the secret immediately after `cdk deploy` finishes, before the EC2 instance completes booting (~2-3 minutes).

---

## Step 4: Retrieve SSH Key

CDK creates an EC2 key pair and stores the private key in SSM Parameter Store.

```bash
# Get the key pair ID
KEY_PAIR_ID=$(aws ec2 describe-key-pairs \
  --key-names "openemr-v2-key" \
  --query "KeyPairs[0].KeyPairId" \
  --output text \
  --region us-west-2)

# Download private key
aws ssm get-parameter \
  --name "/ec2/keypair/${KEY_PAIR_ID}" \
  --with-decryption \
  --query "Parameter.Value" \
  --output text \
  --region us-west-2 > /tmp/openemr-v2-key.pem

chmod 600 /tmp/openemr-v2-key.pem
```

Test SSH access:

```bash
INSTANCE_IP=$(aws ec2 describe-instances \
  --instance-ids i-0xxxxxxxxxxxxxxxxxx \
  --query "Reservations[0].Instances[0].PublicIpAddress" \
  --output text \
  --region us-west-2)

ssh -i /tmp/openemr-v2-key.pem ec2-user@${INSTANCE_IP}
```

---

## Step 5: Monitor Bootstrap

The EC2 user data runs a two-phase bootstrap:

1. **Phase 1 (UserData):** Install Docker, clone repo, write `.env`, start `docker compose up -d`
2. **Phase 2 (bootstrap.sh):** Wait for OpenEMR healthy, register module, register OAuth2 client, get tokens, write tokens to ai-agent, restart ai-agent

Phase 2 runs in the background. Monitor it:

```bash
# Watch bootstrap log (live)
ssh -i /tmp/openemr-v2-key.pem ec2-user@${INSTANCE_IP} \
  "tail -f /home/ec2-user/app/deploy/bootstrap.log"

# Check container status
ssh -i /tmp/openemr-v2-key.pem ec2-user@${INSTANCE_IP} \
  "cd /home/ec2-user/app/deploy && docker compose ps"
```

**Expected timeline:**
| Time | Event |
|------|-------|
| 0:00 | EC2 instance launches |
| ~1:00 | Docker installed, repo cloned |
| ~2:00 | `docker compose up -d` starts |
| ~3:00 | MySQL healthy |
| ~5:00 | OpenEMR healthy (first-time DB init) |
| ~5:30 | Module registered, OAuth2 client created |
| ~6:00 | Tokens written, ai-agent restarted |
| ~6:30 | `bootstrap.log` shows "V2 bootstrap complete" |

**Success indicator:** All three containers show `(healthy)`:

```
NAME                IMAGE                   STATUS
deploy-ai-agent-1   deploy-ai-agent         Up X minutes
deploy-mysql-1      mariadb:11.8            Up X minutes (healthy)
deploy-openemr-1    openemr/openemr:7.0.4   Up X minutes (healthy)
```

---

## Step 6: Seed Patient Data (Optional)

The fresh OpenEMR instance has no patient data. Use Synthea to generate and import synthetic patients:

```bash
ssh -i /tmp/openemr-v2-key.pem ec2-user@${INSTANCE_IP}
cd /home/ec2-user/app/deploy
bash seed_patients.sh --count 100 --compose-dir .
```

**What this does:**
1. Checks if patients already exist (idempotent — skips if > 3 patients)
2. Installs Java in the OpenEMR container
3. Downloads Synthea (synthetic patient generator)
4. Generates 100 CCDA files with conditions, medications, allergies, encounters
5. Imports into OpenEMR via `import_ccda.php`
6. Cleans up temporary files

**Takes ~10-15 minutes.** The Java install and Synthea download are the slowest parts.

**After seeding:** Patients are available in the OpenEMR UI and via the FHIR API. The AI agent can query their data.

---

## Step 7: Verify End-to-End

Run these checks from your local machine:

```bash
DOMAIN="openemr-v2.yourdomain.com"

# 1. OpenEMR UI loads
curl -sf -o /dev/null -w "OpenEMR UI: %{http_code}\n" "https://${DOMAIN}/interface/login/login.php?site=default"

# 2. FHIR API responds
curl -sf -o /dev/null -w "FHIR API: %{http_code}\n" "https://${DOMAIN}/apis/default/fhir/metadata"

# 3. AI Agent health
curl -sf "https://${DOMAIN}/api/health"
# Expected: {"status":"ok"}

# 4. AI Agent chat (with a patient UUID)
curl -s -X POST "https://${DOMAIN}/api/chat" \
  -H "Content-Type: application/json" \
  -d '{"message":"What conditions does this patient have?","patient_id":"4","session_id":"test-1"}' | python3 -m json.tool
```

**Login credentials:** The admin password is randomly generated during bootstrap. Find it:

```bash
ssh -i /tmp/openemr-v2-key.pem ec2-user@${INSTANCE_IP} \
  "grep OE_PASS /home/ec2-user/app/deploy/.env"
```

Login at `https://<domain>/interface/login/login.php?site=default` with username `admin` and the password from the `.env` file.

---

## Post-Deploy: Token Refresh

The AI agent's `TokenManager` automatically refreshes expired access tokens using the password grant. For this to work, the `.env.local` file inside the ai-agent container must have:

```
OPENEMR_CLIENT_ID=<client_id>
OPENEMR_CLIENT_SECRET=<client_secret>
OPENEMR_ACCESS_TOKEN=<jwt_token>
OPENEMR_REFRESH_TOKEN=
OPENEMR_USERNAME=admin
OPENEMR_PASSWORD=<the OE_PASS value>
```

The bootstrap script writes the first four fields. You need to add `OPENEMR_USERNAME` and `OPENEMR_PASSWORD` for auto-refresh to work long-term:

```bash
ssh -i /tmp/openemr-v2-key.pem ec2-user@${INSTANCE_IP}
cd /home/ec2-user/app/deploy

# Get the admin password
OE_PASS=$(grep OE_PASS .env | cut -d= -f2)

# Append credentials to ai-agent's env file
docker compose exec -T ai-agent sh -c "
echo 'OPENEMR_USERNAME=admin' >> /data/.env.local
echo 'OPENEMR_PASSWORD=${OE_PASS}' >> /data/.env.local
"

# Restart to pick up changes
docker compose restart ai-agent
```

After this, the AI agent will auto-refresh tokens indefinitely without manual intervention.

### If token refresh fails completely

Re-bootstrap OAuth2 from scratch:

```bash
ssh -i /tmp/openemr-v2-key.pem ec2-user@${INSTANCE_IP}
cd /home/ec2-user/app/deploy

# Re-run the bootstrap script (idempotent module registration, new OAuth client)
bash bootstrap.sh
```

---

## Tearing Down

### Delete the app stack only (keep VPC)

```bash
cd deploy/infra
cdk destroy OpenemrV2AppStack
```

This destroys the EC2 instance, ALB, secrets, and Route53 record. The VPC remains.

**Data loss warning:** All Docker volumes (database, logs, tokens) are destroyed with the instance.

### Delete everything

```bash
cd deploy/infra
cdk destroy OpenemrV2AppStack OpenemrV2NetworkStack
```

### Manual cleanup (if CDK destroy fails)

```bash
# Delete stuck CloudFormation stack
aws cloudformation delete-stack --stack-name OpenemrV2AppStack --region us-west-2

# If DELETE_FAILED (e.g., non-empty security group):
aws cloudformation delete-stack --stack-name OpenemrV2AppStack --region us-west-2 \
  --retain-resources OpenemrV2Instance7FF851DF
```

---

## Troubleshooting

### Bootstrap didn't run / containers not started

Check the cloud-init log for user data errors:

```bash
ssh -i /tmp/openemr-v2-key.pem ec2-user@${INSTANCE_IP} \
  "sudo cat /var/log/cloud-init-output.log | tail -100"
```

Common causes:
- **GitHub repo not accessible:** Verify the repo is public or configure deploy keys
- **Secrets Manager returned REPLACE_ME:** Update the secret and re-run bootstrap

### OpenEMR stuck as unhealthy

```bash
# Check OpenEMR container logs
ssh ... "cd /home/ec2-user/app/deploy && docker compose logs openemr --tail=50"

# Check Apache error log inside container
ssh ... "cd /home/ec2-user/app/deploy && docker compose exec -T openemr tail -30 /var/log/apache2/error.log"
```

Common causes:
- **Module bootstrap error** (`require(/vendor/autoload.php): Failed`): The `openemr.bootstrap.php` must NOT construct a new `ModulesClassLoader`. It must use the `$classLoader` variable injected by `ModulesApplication::loadCustomModule()`. See [Known Gotchas](#known-gotchas).
- **MySQL not ready:** Wait longer, or check `docker compose logs mysql`.

### AI Agent returning empty responses

```bash
# Check ai-agent logs
ssh ... "cd /home/ec2-user/app/deploy && docker compose logs ai-agent --tail=30"

# Verify tokens are set
ssh ... "cd /home/ec2-user/app/deploy && docker compose exec -T ai-agent cat /data/.env.local"

# Test FHIR API from inside ai-agent
ssh ... 'cd /home/ec2-user/app/deploy && docker compose exec -T ai-agent python3 -c "
import httpx, asyncio
async def test():
    from app.auth import token_manager
    h = await token_manager.get_headers()
    async with httpx.AsyncClient(verify=False) as c:
        r = await c.get(\"https://openemr:443/apis/default/fhir/Patient?_count=3\", headers=h)
        print(r.status_code, r.text[:200])
asyncio.run(test())
"'
```

Common causes:
- **Expired token + no password in env:** Add `OPENEMR_USERNAME` and `OPENEMR_PASSWORD` to `/data/.env.local` (see [Token Refresh](#post-deploy-token-refresh))
- **USE_MOCK_DATA=true:** Check `.env` has `USE_MOCK_DATA=false`
- **Integer PID vs UUID:** The module passes integer PIDs from `$_SESSION['pid']`. The ai-agent's `resolve_patient_uuid()` translates these to FHIR UUIDs via `Patient?identifier=<pid>`. If this function is missing, all queries return empty.

### CloudFormation stuck in UPDATE_ROLLBACK_FAILED

This happens when CDK tries to update a terminated/broken instance:

```bash
# Skip the broken resource and continue rollback
aws cloudformation continue-update-rollback \
  --stack-name OpenemrV2AppStack \
  --resources-to-skip "OpenemrV2Instance7FF851DF" \
  --region us-west-2

# Then destroy and redeploy
cdk destroy OpenemrV2AppStack
cdk deploy OpenemrV2AppStack
```

### EC2 instance replacement (force new user data)

CloudFormation doesn't auto-replace EC2 instances when user data changes (it only updates in-place, but user data only runs on first boot). To force replacement:

**Option A:** Terminate the instance and redeploy:
```bash
INSTANCE_ID=$(aws cloudformation describe-stack-resources \
  --stack-name OpenemrV2AppStack \
  --query "StackResources[?LogicalResourceId=='OpenemrV2Instance7FF851DF'].PhysicalResourceId" \
  --output text --region us-west-2)

aws ec2 terminate-instances --instance-ids ${INSTANCE_ID} --region us-west-2
# Wait for CloudFormation to detect... but it WON'T auto-heal (no ASG).
# Must delete and redeploy the stack:
cdk destroy OpenemrV2AppStack && cdk deploy OpenemrV2AppStack
```

**Option B:** Add a trivial change to force template diff:
```typescript
// In app-stack-v2.ts, add a comment to user data to change the template hash
userData.addCommands('# force-replace-v2');
```
Then `cdk deploy`. CloudFormation will replace the instance.

---

## Known Gotchas

### 1. openemr.bootstrap.php must use injected variables

OpenEMR's `ModulesApplication::loadCustomModule()` calls `include('openemr.bootstrap.php')` with `$classLoader` and `$eventDispatcher` already in scope. The module bootstrap must NOT:
- Construct a new `ModulesClassLoader` (the `$webRootPath` won't be set correctly during REST API requests)
- Use `OEGlobalsBag::getInstance()` (returns null/empty during API bootstrap)

**Correct:**
```php
$classLoader->registerNamespaceIfNotExists(
    'OpenEMR\\Modules\\AiAssistant\\',
    __DIR__ . DIRECTORY_SEPARATOR . 'src'
);
$bootstrap = new Bootstrap($eventDispatcher);
```

**Wrong (causes 500 on all API endpoints):**
```php
$file = OEGlobalsBag::getInstance()->get('fileroot');  // Returns empty!
$classLoader = new ModulesClassLoader($file);           // require('/vendor/autoload.php') fails!
```

### 2. The admin password is in .env, not hardcoded

The V2 deployment generates a random `OE_PASS` at boot time (32-char hex). It's only written to `/home/ec2-user/app/deploy/.env`. This is different from local dev where the password is `pass`.

### 3. Password grant does not return refresh tokens

OpenEMR's password grant (`grant_type=password`) does not include a `refresh_token` in the response, even with `offline_access` scope. The AI agent's `TokenManager` handles this by falling back to password grant when no refresh token is available. This requires `OPENEMR_USERNAME` and `OPENEMR_PASSWORD` in the env file.

### 4. FHIR API uses UUIDs, not integer PIDs

The OpenEMR UI uses integer PIDs (`$_SESSION['pid']`), but the FHIR API uses UUIDs (e.g., `a12d8106-1647-4630-bc13-24a5fba51444`). The AI agent resolves this via `Patient?identifier=<pid>` which finds the patient by their PT-type identifier (the PID is stored as a FHIR identifier).

### 5. Module volume mount is critical

The `docker-compose.yml` bind-mounts `../oe-module-ai-assistant` into the container:
```yaml
- ../oe-module-ai-assistant:/var/www/localhost/htdocs/openemr/interface/modules/custom_modules/oe-module-ai-assistant
```
If the directory doesn't exist on the host, the mount creates an empty directory and the module won't load. Ensure the git clone includes the `oe-module-ai-assistant/` directory.

### 6. Module needs composer install (for vendor/autoload.php)

Even though the module has no external dependencies, OpenEMR's `ModulesClassLoader` requires `vendor/autoload.php` to exist in the module directory. Run:
```bash
docker compose exec -T openemr sh -c \
  "cd /var/www/localhost/htdocs/openemr/interface/modules/custom_modules/oe-module-ai-assistant && composer install --no-dev"
```
This is now handled by the bootstrap script, but verify if issues occur.

### 7. Docker Buildx is required

The AI agent Dockerfile is built by `docker compose build`. Without the Buildx plugin, Docker Compose v2 fails. The user data installs Buildx, but if doing a manual deploy, ensure it's present:
```bash
docker buildx version  # Should show buildx version
```

### 8. ALB path routing: /api/* goes to AI agent

The ALB routes `/api/*` to the AI agent (port 8000) and everything else to OpenEMR (port 443). This means:
- `https://domain.com/api/chat` → AI agent
- `https://domain.com/api/health` → AI agent
- `https://domain.com/apis/default/fhir/Patient` → OpenEMR (note: `/apis/`, not `/api/`)

The OpenEMR FHIR API lives at `/apis/` (with an 's'), so there's no conflict.

### 9. Docker commands may need sudo on EC2

Even though `ec2-user` is in the `docker` group, a fresh shell session after user data may not have the group applied. Use `sudo docker compose ...` or `newgrp docker` to pick up the group.

### 10. SCP requires two steps

Files cloned by user data are owned by root. To update them:
```bash
scp -i /tmp/openemr-v2-key.pem file.py ec2-user@IP:/tmp/file.py
ssh -i /tmp/openemr-v2-key.pem ec2-user@IP "sudo cp /tmp/file.py /home/ec2-user/app/path/to/file.py"
```

Or use `chmod u+w` if the file is already owned by ec2-user.

---

## Architecture Details

### CDK Stack Structure

```
deploy/infra/bin/infra.ts          # Entry point — instantiates both stacks
deploy/infra/lib/config.ts         # Shared configuration (domains, instance type)
deploy/infra/lib/network-stack.ts  # VPC, subnets, security groups
deploy/infra/lib/app-stack-v2.ts   # EC2, ALB, Secrets, Route53, user data bootstrap
```

### Network Layout

| Resource | Details |
|----------|---------|
| VPC | 2 AZs, public subnets only, no NAT gateway |
| ALB SG | Inbound: 80, 443 from 0.0.0.0/0 |
| EC2 SG | Inbound: 80, 443, 8000 from ALB SG; 22 from 0.0.0.0/0 |
| ALB | Internet-facing, HTTPS listener with ACM cert |
| Routing | `/api/*` → AI Agent :8000; default → OpenEMR :443 |
| DNS | Route53 A record → ALB |

### Docker Compose Services

| Service | Image | Ports | Health Check |
|---------|-------|-------|-------------|
| `mysql` | `mariadb:11.8` | 3306 (internal) | `healthcheck.sh --connect` |
| `openemr` | `openemr/openemr:7.0.4` | 80, 443 | `curl https://localhost/apis/default/fhir/metadata` |
| `ai-agent` | Built from `../ai-agent/Dockerfile` | 8000 | `GET /api/health` |

### Docker Volumes

| Volume | Mount Point | Purpose |
|--------|-------------|---------|
| `databasevolume` | `/var/lib/mysql` | MariaDB data |
| `logvolume` | `/var/log` | OpenEMR logs |
| `sitevolume` | `/var/www/.../openemr/sites` | OpenEMR site config |
| `agentdata` | `/data` | AI Agent OAuth tokens (`.env.local`) |
| bind mount | `.../custom_modules/oe-module-ai-assistant` | PHP module source |

### Bootstrap Sequence (app-stack-v2.ts)

```
UserData (runs as root, synchronous):
  1. dnf install docker git jq
  2. Install Docker Compose + Buildx plugins
  3. git clone repo → /home/ec2-user/app/
  4. Fetch API keys from Secrets Manager (IMDSv2 for region)
  5. Write deploy/.env (random MySQL + admin passwords)
  6. docker compose up -d
  7. Write bootstrap.sh and run it with nohup

bootstrap.sh (runs in background):
  8. Wait for OpenEMR healthy (up to 10 minutes)
  9. INSERT module into `modules` table (idempotent)
  10. INSERT oe_ai_agent_url into `globals` table (upsert)
  11. POST to /oauth2/default/registration → get client_id + client_secret
  12. UPDATE oauth_clients SET is_enabled = 1
  13. POST to /oauth2/default/token (password grant) → get access_token
  14. Write tokens to ai-agent's /data/.env.local
  15. docker compose restart ai-agent
```

---

## Reference: All Environment Variables

### deploy/.env (generated by user data)

| Variable | Source | Example |
|----------|--------|---------|
| `OPENAI_API_KEY` | Secrets Manager | `sk-proj-...` |
| `LANGCHAIN_API_KEY` | Secrets Manager | `lsv2_pt_...` |
| `DOMAIN_NAME` | config.ts | `openemr-v2.pakhunchan.com` |
| `MYSQL_ROOT_PASSWORD` | `openssl rand -hex 16` | `a1b2c3d4e5f6...` |
| `OE_PASS` | `openssl rand -hex 16` | `f6e5d4c3b2a1...` |
| `USE_MOCK_DATA` | Hardcoded | `false` |

### OpenEMR container environment (docker-compose.yml)

| Variable | Value | Notes |
|----------|-------|-------|
| `MYSQL_HOST` | `mysql` | Docker Compose service name |
| `MYSQL_ROOT_PASS` | From `.env` | |
| `MYSQL_USER` | `openemr` | Hardcoded |
| `MYSQL_PASS` | `openemr` | Hardcoded |
| `OE_USER` | `admin` | |
| `OE_PASS` | From `.env` | Admin password |
| `OPENEMR_SETTING_site_addr_oath` | `https://${DOMAIN_NAME}` | OAuth redirect base URL |
| `OPENEMR_SETTING_rest_fhir_api` | `1` | Enable FHIR API |
| `OPENEMR_SETTING_rest_api` | `1` | Enable REST API |
| `OPENEMR_SETTING_oauth_password_grant` | `3` | Enable password grant |

### AI Agent container environment (docker-compose.yml)

| Variable | Value | Notes |
|----------|-------|-------|
| `OPENEMR_FHIR_URL` | `https://openemr:443/apis/default/fhir` | Internal Docker network |
| `OPENEMR_TOKEN_URL` | `https://openemr:443/oauth2/default/token` | Internal Docker network |
| `OPENEMR_ENV_FILE` | `/data/.env.local` | Mounted via `agentdata` volume |
| `USE_MOCK_DATA` | `false` | From `.env` |
| `OPENAI_API_KEY` | From `.env` | |
| `LANGCHAIN_TRACING_V2` | `true` | LangSmith tracing enabled |
| `LANGCHAIN_API_KEY` | From `.env` | |
| `LANGCHAIN_PROJECT` | `OpenEMR` | LangSmith project name |

### AI Agent /data/.env.local (written by bootstrap.sh)

| Variable | Source | Notes |
|----------|--------|-------|
| `OPENEMR_CLIENT_ID` | OAuth2 registration | |
| `OPENEMR_CLIENT_SECRET` | OAuth2 registration | |
| `OPENEMR_ACCESS_TOKEN` | Password grant | Expires after 1 hour |
| `OPENEMR_REFRESH_TOKEN` | Password grant | Usually empty (not returned) |
| `OPENEMR_USERNAME` | Manual addition | `admin` — needed for auto-refresh |
| `OPENEMR_PASSWORD` | Manual addition | Same as `OE_PASS` — needed for auto-refresh |
