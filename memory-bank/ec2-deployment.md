# EC2 Hotfix & Maintenance Procedures

These procedures are for **updating an existing EC2 deployment** (pushing code fixes, re-bootstrapping tokens, debugging). For provisioning new infrastructure from scratch, see [new-ec2-deployment.md](new-ec2-deployment.md).

## Connection Details

### V2 (current production)
- **Instance IP:** `34.223.2.89`
- **Instance ID:** `i-052f9510e492a70f2`
- **SSH key:** `/tmp/openemr-v2-key.pem`
- **Public URL:** `https://openemr-v2.pakhunchan.com`
- **Admin password:** see `/home/ec2-user/app/deploy/.env` (`OE_PASS` field)
- **App directory on EC2:** `/home/ec2-user/app/`
- **Docker compose dir:** `/home/ec2-user/app/deploy/`

```bash
# SSH access (V2)
ssh -i /tmp/openemr-v2-key.pem ec2-user@34.223.2.89
```

### V1 (legacy)
- **Instance IP:** `35.89.121.172`
- **Instance ID:** `i-0c1200e77873c029a`
- **SSH key:** `/tmp/openemr-key.pem`
- **Public URL:** `https://openemr.pakhunchan.com`

```bash
# SSH access (V1)
ssh -i /tmp/openemr-key.pem ec2-user@35.89.121.172

# SSM access (no key needed)
aws ssm start-session --target i-0c1200e77873c029a
```

## File Ownership

The repo at `/home/ec2-user/app/` is cloned by the root user during EC2 user data boot. Files are `chown`ed to `ec2-user`, but some operations still need `sudo`:
- `sudo docker compose ...`
- `sudo cp ... /home/ec2-user/app/...`

When SCPing files, SCP to `/tmp/` first, then `sudo cp` into place.

## Architecture

The `oe-module-ai-assistant/` directory is **bind-mounted** into the OpenEMR container:

```yaml
# deploy/docker-compose.yml line 27
volumes:
  - ../oe-module-ai-assistant:/var/www/localhost/htdocs/openemr/interface/modules/custom_modules/oe-module-ai-assistant
```

This means any file change on the host is immediately visible inside the container — no restart needed. OpenEMR re-reads the PHP on each request.

The ai-agent stores its OAuth tokens on a Docker **named volume** at `/data/.env.local` inside the container (volume `agentdata`).

## Deploying Code Changes to oe-module-ai-assistant

Since the module is bind-mounted, just update the files on the EC2 host. No container restart needed — changes are live on the next HTTP request.

### Quick reference: pushing file updates (bind mount already exists)

When the bind mount is already configured in `docker-compose.yml`, deploying is just SCP + cp. No Docker or compose changes needed.

```bash
# Single file
scp -i $KEY -o StrictHostKeyChecking=no \
  ./oe-module-ai-assistant/path/to/File.php \
  ec2-user@$IP:/tmp/File.php
ssh -i $KEY ec2-user@$IP \
  'sudo cp /tmp/File.php /home/ec2-user/app/oe-module-ai-assistant/path/to/File.php'

# Multiple files / whole directory
scp -r -i $KEY -o StrictHostKeyChecking=no \
  ./oe-module-ai-assistant/ \
  ec2-user@$IP:/tmp/oe-module-ai-assistant/
ssh -i $KEY ec2-user@$IP \
  'sudo cp -r /tmp/oe-module-ai-assistant/ /home/ec2-user/app/oe-module-ai-assistant/'
```

Verify the file landed inside the container:

```bash
ssh -i $KEY ec2-user@$IP \
  'sudo docker compose -f /home/ec2-user/app/deploy/docker-compose.yml exec -T openemr \
    cat /var/www/localhost/htdocs/openemr/interface/modules/custom_modules/oe-module-ai-assistant/path/to/File.php'
```

**Why this works:** The bind mount in `docker-compose.yml` maps the host directory directly into the container. Updating files on the host is immediately reflected inside the container. PHP is re-read on each request, so there's zero downtime.

### Full example (V1)

```bash
# Step 1: SCP files to /tmp (can't SCP directly due to permissions)
scp -i /tmp/openemr-key.pem -o StrictHostKeyChecking=no \
  ./oe-module-ai-assistant/openemr.bootstrap.php \
  ec2-user@35.89.121.172:/tmp/openemr.bootstrap.php

# Step 2: sudo cp into the app directory
ssh -i /tmp/openemr-key.pem ec2-user@35.89.121.172 \
  'sudo cp /tmp/openemr.bootstrap.php /home/ec2-user/app/oe-module-ai-assistant/openemr.bootstrap.php'

# Step 3: Verify inside container
ssh -i /tmp/openemr-key.pem ec2-user@35.89.121.172 \
  'sudo docker compose -f /home/ec2-user/app/deploy/docker-compose.yml exec openemr cat /var/www/localhost/htdocs/openemr/interface/modules/custom_modules/oe-module-ai-assistant/openemr.bootstrap.php'
```

## Bootstrapping OAuth Tokens for the AI Agent

The ai-agent needs valid OAuth tokens to make FHIR API calls. Tokens are stored at `/data/.env.local` inside the ai-agent container.

### When tokens need bootstrapping
- After initial deployment
- After tokens expire and refresh token is also invalid
- After OpenEMR container is recreated (DB volumes persist but OAuth clients may need re-registration)

### Procedure (password grant, no Playwright needed)

Run this Python script on EC2 (Python 3 is available, no extra deps needed):

```bash
# Upload and run:
scp -i /tmp/openemr-key.pem bootstrap_tokens_ec2.py ec2-user@35.89.121.172:/tmp/
ssh -i /tmp/openemr-key.pem ec2-user@35.89.121.172 'python3 /tmp/bootstrap_tokens_ec2.py'
```

The script does:
1. Registers a new OAuth2 client (curl inside openemr container)
2. Enables it in the DB (mariadb exec)
3. Gets tokens via password grant (includes `offline_access` for refresh token)
4. Writes tokens to ai-agent's `/data/.env.local`
5. Restarts ai-agent

**Key details:**
- The admin password is `pass` (the `OE_PASS` in `.env` is only used during initial setup; the DB retains whatever was set first)
- Password grant is enabled via `OPENEMR_SETTING_oauth_password_grant: 3` in docker-compose.yml
- Must include `offline_access` in scope to get a refresh token
- The token URL inside Docker network is `https://openemr:443/oauth2/default/token`
- `client_secret` is returned during registration — must be saved alongside tokens

### Quick manual bootstrap (if script not available)

```bash
ssh -i /tmp/openemr-key.pem ec2-user@35.89.121.172
cd /home/ec2-user/app/deploy

# Register client
REG=$(sudo docker compose exec -T openemr curl -sk -X POST https://localhost/oauth2/default/registration \
  -H "Content-Type: application/json" \
  -d '{"application_type":"private","redirect_uris":["https://localhost"],"client_name":"AI Agent","token_endpoint_auth_method":"client_secret_post","contacts":["admin@localhost"],"scope":"openid offline_access api:fhir user/AllergyIntolerance.read user/Condition.read user/Encounter.read user/Immunization.read user/MedicationRequest.read user/Observation.read user/Patient.read user/Procedure.read"}')

CLIENT_ID=$(echo "$REG" | python3 -c "import sys,json; print(json.load(sys.stdin)['client_id'])")
CLIENT_SECRET=$(echo "$REG" | python3 -c "import sys,json; print(json.load(sys.stdin)['client_secret'])")

# Enable in DB
sudo docker compose exec -T mysql mariadb -u openemr -popenemr openemr \
  -e "UPDATE oauth_clients SET is_enabled = 1 WHERE client_id = '$CLIENT_ID';"

# Get tokens (use Python for URL encoding since password may have special chars)
python3 -c "
import urllib.parse, subprocess, json
data = urllib.parse.urlencode({
    'grant_type': 'password', 'client_id': '$CLIENT_ID', 'client_secret': '$CLIENT_SECRET',
    'user_role': 'users', 'username': 'admin', 'password': 'pass',
    'scope': 'openid offline_access api:fhir user/AllergyIntolerance.read user/Condition.read user/Encounter.read user/Immunization.read user/MedicationRequest.read user/Observation.read user/Patient.read user/Procedure.read'
})
r = subprocess.run(['sudo','docker','compose','exec','-T','openemr','curl','-sk','-X','POST','https://localhost/oauth2/default/token','-H','Content-Type: application/x-www-form-urlencoded','-d',data], capture_output=True, text=True)
t = json.loads(r.stdout)
print(f\"OPENEMR_CLIENT_ID=$CLIENT_ID\nOPENEMR_CLIENT_SECRET=$CLIENT_SECRET\nOPENEMR_ACCESS_TOKEN={t['access_token']}\nOPENEMR_REFRESH_TOKEN={t.get('refresh_token','')}\")
" | sudo docker compose exec -T ai-agent sh -c "cat > /data/.env.local"

# Restart to pick up tokens
sudo docker compose restart ai-agent
```

## Verification Checklist

After any deployment change, verify:

```bash
# 1. OpenEMR health (inside container)
ssh ... 'curl -sk -o /dev/null -w "%{http_code}" https://localhost/apis/default/fhir/metadata'
# Expected: 200

# 2. Public URL through ALB
curl -sf -o /dev/null -w "%{http_code}" "https://openemr.pakhunchan.com/apis/default/fhir/metadata"
# Expected: 200

# 3. AI agent health
curl -sf "https://openemr.pakhunchan.com/api/health"
# Expected: {"status":"ok"}

# 4. Container health
ssh ... 'cd /home/ec2-user/app/deploy && sudo docker compose ps'
# Expected: all containers (healthy)

# 5. Test actual chat (triggers FHIR calls if USE_MOCK_DATA=false)
curl -s -X POST "https://openemr.pakhunchan.com/api/chat" \
  -H "Content-Type: application/json" \
  -d '{"message":"What medications?","patient_id":"<uuid>","conversation_id":"test"}'
```

## Deploying Code Changes to ai-agent (Python)

Python code changes require a container rebuild + restart (unlike the PHP module which is live-reloaded).

```bash
# Step 1: SCP the app directory to /tmp
scp -i /tmp/openemr-key.pem -r ai-agent/app ec2-user@35.89.121.172:/tmp/ai-agent-app

# Step 2: Copy into place, rebuild, and restart
ssh -i /tmp/openemr-key.pem ec2-user@35.89.121.172 '
  sudo cp -r /tmp/ai-agent-app/* /home/ec2-user/app/ai-agent/app/ &&
  rm -rf /tmp/ai-agent-app &&
  cd /home/ec2-user/app/deploy &&
  sudo docker compose build ai-agent &&
  sudo docker compose up -d ai-agent
'

# Step 3: Verify
ssh -i /tmp/openemr-key.pem ec2-user@35.89.121.172 '
  cd /home/ec2-user/app/deploy &&
  sudo docker compose ps &&
  curl -sf http://localhost:8000/api/health
'
```

**Note:** If dependencies changed (pyproject.toml), the Docker build will install them. If only app code changed, the cached pip layer is reused and only the final COPY step runs.

## Full Deploy Procedure (both components)

When both oe-module-ai-assistant and ai-agent have changes:

```bash
# 1. Deploy PHP module (live instantly, no restart)
scp -i /tmp/openemr-key.pem -r oe-module-ai-assistant/public ec2-user@35.89.121.172:/tmp/oe-module-public
ssh -i /tmp/openemr-key.pem ec2-user@35.89.121.172 \
  'sudo cp -r /tmp/oe-module-public/* /home/ec2-user/app/oe-module-ai-assistant/public/ && rm -rf /tmp/oe-module-public'

# 2. Deploy Python agent (rebuild + restart)
scp -i /tmp/openemr-key.pem -r ai-agent/app ec2-user@35.89.121.172:/tmp/ai-agent-app
ssh -i /tmp/openemr-key.pem ec2-user@35.89.121.172 '
  sudo cp -r /tmp/ai-agent-app/* /home/ec2-user/app/ai-agent/app/ &&
  rm -rf /tmp/ai-agent-app &&
  cd /home/ec2-user/app/deploy &&
  sudo docker compose build ai-agent &&
  sudo docker compose up -d ai-agent
'

# 3. Verify
ssh -i /tmp/openemr-key.pem ec2-user@35.89.121.172 '
  cd /home/ec2-user/app/deploy &&
  sudo docker compose ps &&
  curl -sf http://localhost:8000/api/health
'
```

## Known Gotchas

1. **openemr.bootstrap.php must use injected variables.** OpenEMR's `ModulesApplication::loadCustomModule()` provides `$classLoader` and `$eventDispatcher` via `include()`. Do NOT construct `ModulesClassLoader` manually or use `OEGlobalsBag` — both fail during REST API bootstrapping (empty fileroot, null kernel).

2. **OE_PASS in `.env` may not match the actual admin password.** The password is only set during initial DB setup. If the DB volume persists across reconfigurations, the original password sticks. Current admin password is `pass`.

3. **USE_MOCK_DATA defaults to `true`** in docker-compose.yml. The mock data only covers hardcoded patient UUIDs. Real patient UUIDs from the UI fall through to real FHIR calls, so valid tokens are always needed in practice.

4. **Refresh tokens are single-use.** Each refresh rotates the token. The ai-agent's `TokenManager` handles this automatically (writes new tokens to disk after each refresh). If a refresh fails, must re-bootstrap from scratch.

5. **SCP requires two steps** due to file ownership. Always SCP to `/tmp/` then `sudo cp` to the app directory.

6. **Docker commands need sudo** on EC2. The ec2-user is in the docker group but the socket permissions sometimes require sudo. This includes `docker compose build` — the buildx plugin is only discoverable with sudo.

8. **docker-buildx plugin was a stub on V1.** The file at `/usr/local/lib/docker/cli-plugins/docker-buildx` was a 9-byte placeholder ("Not Found"). Fixed on 2026-02-27 by installing the real binary: `sudo curl -fsSL https://github.com/docker/buildx/releases/download/v0.19.3/buildx-v0.19.3.linux-amd64 -o /usr/local/lib/docker/cli-plugins/docker-buildx && sudo chmod +x /usr/local/lib/docker/cli-plugins/docker-buildx`. If a new EC2 instance has the same problem, apply this fix.

7. **Module must be registered in the `modules` DB table** for OpenEMR to load it. The v2 bootstrap script handles this. To check: `sudo docker compose exec -T mysql mariadb -u openemr -popenemr openemr -e "SELECT mod_name, mod_active FROM modules WHERE mod_directory='oe-module-ai-assistant';"`
