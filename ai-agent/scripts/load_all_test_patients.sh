#!/bin/bash
# ============================================================================
# load_all_test_patients.sh — Run all test patient SQL scripts
# ============================================================================
#
# Usage:
#   Local:
#     cd openemr/docker/development-easy
#     bash ../../ai-agent/scripts/load_all_test_patients.sh
#
#   EC2 (from local machine — handles SCP + SSH automatically):
#     bash ai-agent/scripts/load_all_test_patients.sh --ec2
#
#   EC2 with custom SSH key / host:
#     SSH_KEY=~/.ssh/my-key.pem EC2_HOST=1.2.3.4 bash ai-agent/scripts/load_all_test_patients.sh --ec2
#
#   EC2 (already on the box):
#     bash load_all_test_patients.sh --remote
#
# ============================================================================

set -e

SCRIPTS=(
  create_test_patient.sql
  create_test_patient_lymphoma.sql
  create_test_patient_afib.sql
  create_test_patient_diabetes.sql
  create_test_patient_sle.sql
)

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

failed=0
loaded=0

if [[ "$1" == "--ec2" ]]; then
  # EC2 mode — run from local machine, SCP files then SSH to execute
  SSH_KEY="${SSH_KEY:-/tmp/openemr-key.pem}"
  EC2_HOST="${EC2_HOST:-35.89.121.172}"
  EC2_USER="${EC2_USER:-ec2-user}"
  SSH_OPTS="-i $SSH_KEY -o StrictHostKeyChecking=no"
  COMPOSE_DIR="/home/ec2-user/app/deploy"

  if [[ ! -f "$SSH_KEY" ]]; then
    echo "Error: SSH key not found: $SSH_KEY"
    echo "Set SSH_KEY env var to the correct path."
    exit 1
  fi

  echo "=== Loading test patients (EC2 push mode) ==="
  echo "Host: $EC2_USER@$EC2_HOST"
  echo "SSH key: $SSH_KEY"
  echo ""

  # Build list of full paths for SCP
  scp_files=()
  for sql in "${SCRIPTS[@]}"; do
    scp_files+=("$SCRIPT_DIR/$sql")
  done

  echo "--- Uploading SQL files to EC2 ---"
  if ! scp $SSH_OPTS "${scp_files[@]}" "$EC2_USER@$EC2_HOST:/tmp/"; then
    echo "Error: SCP failed. Aborting."
    exit 1
  fi
  echo "OK: ${#scp_files[@]} files uploaded to /tmp/"
  echo ""

  for sql in "${SCRIPTS[@]}"; do
    echo "--- Loading $sql ---"
    if ssh $SSH_OPTS "$EC2_USER@$EC2_HOST" \
        "sudo docker compose -f $COMPOSE_DIR/docker-compose.yml exec -T mysql mariadb -u openemr -popenemr openemr < /tmp/$sql"; then
      echo "OK: $sql"
      ((loaded++))
    else
      echo "FAILED: $sql"
      ((failed++))
    fi
    echo ""
  done

elif [[ "$1" == "--remote" ]]; then
  # Remote mode — already on the EC2 box
  COMPOSE_DIR="/home/ec2-user/app/deploy"
  echo "=== Loading test patients (EC2 remote mode) ==="
  echo "Compose dir: $COMPOSE_DIR"
  echo ""

  for sql in "${SCRIPTS[@]}"; do
    echo "--- Loading $sql ---"
    if sudo docker compose -f "$COMPOSE_DIR/docker-compose.yml" exec -T mysql \
        mariadb -u openemr -popenemr openemr < "$SCRIPT_DIR/$sql"; then
      echo "OK: $sql"
      ((loaded++))
    else
      echo "FAILED: $sql"
      ((failed++))
    fi
    echo ""
  done
else
  # Local mode
  COMPOSE_DIR="$(cd "$SCRIPT_DIR/../../openemr/docker/development-easy" 2>/dev/null && pwd)"
  if [[ -z "$COMPOSE_DIR" || ! -f "$COMPOSE_DIR/docker-compose.yml" ]]; then
    echo "Error: Cannot find docker-compose.yml"
    echo "Expected at: <repo>/openemr/docker/development-easy/docker-compose.yml"
    echo ""
    echo "Make sure you're running from the repo root or the script is in ai-agent/scripts/"
    exit 1
  fi
  echo "=== Loading test patients (local mode) ==="
  echo "Compose dir: $COMPOSE_DIR"
  echo ""

  for sql in "${SCRIPTS[@]}"; do
    echo "--- Loading $sql ---"
    if docker compose -f "$COMPOSE_DIR/docker-compose.yml" exec -T mysql \
        mariadb -u openemr -popenemr openemr < "$SCRIPT_DIR/$sql"; then
      echo "OK: $sql"
      ((loaded++))
    else
      echo "FAILED: $sql"
      ((failed++))
    fi
    echo ""
  done
fi

echo "=== Summary ==="
echo "Loaded: $loaded / ${#SCRIPTS[@]}"
if [[ $failed -gt 0 ]]; then
  echo "Failed: $failed"
  exit 1
else
  echo "All test patients loaded successfully."
fi
