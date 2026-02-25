#!/usr/bin/env bash
# seed_patients.sh — Generate and import synthetic patient data into OpenEMR
# using Synthea CCDA export + OpenEMR's import_ccda.php.
#
# Usage: bash seed_patients.sh [--count N] [--compose-dir DIR]
set -euo pipefail

COUNT=100
COMPOSE_DIR="."

while [[ $# -gt 0 ]]; do
    case "$1" in
        --count) COUNT="$2"; shift 2 ;;
        --compose-dir) COMPOSE_DIR="$2"; shift 2 ;;
        *) echo "Unknown arg: $1" >&2; exit 1 ;;
    esac
done

DC="docker compose -f ${COMPOSE_DIR}/docker-compose.yml"

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"; }

# ── Idempotency check ─────────────────────────────────────────────────
log "Checking existing patient count..."
PATIENT_COUNT=$($DC exec -T openemr sh -c "
    php -r \"
        require_once '/var/www/localhost/htdocs/openemr/sites/default/sqlconf.php';
        \\\$c = new mysqli(\\\$host, \\\$login, \\\$pass, \\\$dbase, (int)\\\$port);
        \\\$r = \\\$c->query('SELECT COUNT(*) AS cnt FROM patient_data WHERE pid > 0');
        echo \\\$r->fetch_assoc()['cnt'];
    \"
")

if [[ "$PATIENT_COUNT" -gt 3 ]]; then
    log "Found ${PATIENT_COUNT} patients — already seeded. Skipping."
    exit 0
fi
log "Found ${PATIENT_COUNT} patients. Seeding ${COUNT} via Synthea..."

# ── Install Java ───────────────────────────────────────────────────────
log "Installing Java runtime..."
$DC exec -T openemr apk add --no-cache openjdk11-jre

# ── Download Synthea ───────────────────────────────────────────────────
log "Downloading Synthea..."
$DC exec -T openemr sh -c '
    mkdir -p /tmp/synthea && cd /tmp/synthea &&
    wget -q --retry-connrefused --waitretry=5 --tries=3 \
        https://github.com/synthetichealth/synthea/releases/download/master-branch-latest/synthea-with-dependencies.jar
'

# ── Generate CCDA files ───────────────────────────────────────────────
log "Generating ${COUNT} synthetic patients..."
$DC exec -T openemr sh -c "
    cd /tmp/synthea &&
    java -jar synthea-with-dependencies.jar \
        --exporter.fhir.export false \
        --exporter.ccda.export true \
        --generate.only_alive_patients true \
        -p ${COUNT}
"

# ── Import into OpenEMR ───────────────────────────────────────────────
log "Importing CCDAs into OpenEMR..."
$DC exec -T openemr sh -c '
    IMPORT_SCRIPT=/var/www/localhost/htdocs/openemr/contrib/util/ccda_import/import_ccda.php

    sed -i "s@exit;@//exit;@" "$IMPORT_SCRIPT"
    export OPENEMR_ENABLE_CCDA_IMPORT=1

    php "$IMPORT_SCRIPT" \
        --sourcePath=/tmp/synthea/output/ccda \
        --site=default \
        --openemrPath=/var/www/localhost/htdocs/openemr \
        --isDev=true

    sed -i "s@//exit;@exit;@" "$IMPORT_SCRIPT"
'

# ── Cleanup ───────────────────────────────────────────────────────────
log "Cleaning up Synthea files..."
$DC exec -T openemr rm -rf /tmp/synthea

log "Done. ${COUNT} patients imported."
