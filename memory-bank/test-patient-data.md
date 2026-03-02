# Test Patient Data Generation

## Overview

We created a realistic test patient (Maria Test Alvarez) to demonstrate cross-specialty coordination failures. The data lives in a self-contained SQL script that can be run on any OpenEMR instance.

**Script:** `ai-agent/scripts/create_test_patient.sql`

## How the Data Was Generated

### 1. Schema Discovery

Queried the live local MariaDB to get exact column definitions for all tables involved:

```bash
cd openemr/docker/development-easy
docker compose exec -T mysql mariadb -u openemr -popenemr openemr -e "DESCRIBE <table>;"
```

Tables inspected: `users`, `patient_data`, `lists`, `form_encounter`, `forms`, `prescriptions`, `form_clinical_notes`, `sequences`.

Also queried existing rows to understand data patterns (e.g., `pid` = `id` in patient_data, `form_id` linkage chain, drug lookup codes for `form`, `route`, `interval`, `unit` fields in prescriptions).

### 2. Lookup Codes for Prescriptions

Prescription fields like `form`, `route`, `interval`, and `unit` are integer references to `list_options`:

```sql
SELECT option_id, title FROM list_options WHERE list_id = 'drug_form';
-- 2 = tablet

SELECT option_id, title FROM list_options WHERE list_id = 'drug_route';
-- 1 = Per Oris (oral)

SELECT option_id, title FROM list_options WHERE list_id = 'drug_interval';
-- 1 = b.i.d., 9 = Daily, 19 = Weekly

SELECT option_id, title FROM list_options WHERE list_id = 'drug_units';
-- 1 = mg
```

### 3. Dynamic ID Allocation

The script uses SQL session variables to avoid ID collisions on any instance:

```sql
-- Patient PID: next available after current max
SET @new_pid = (SELECT COALESCE(MAX(pid), 0) + 1 FROM patient_data);

-- Encounter numbers: max of form_encounter and sequences table
SET @base_enc = (SELECT GREATEST(
  COALESCE((SELECT MAX(encounter) FROM form_encounter), 0),
  COALESCE((SELECT id FROM sequences LIMIT 1), 0)
) + 1);

-- Clinical note form_ids: max across both form_clinical_notes and forms
SET @base_form_id = (SELECT GREATEST(
  COALESCE((SELECT MAX(form_id) FROM form_clinical_notes), 0),
  COALESCE((SELECT MAX(form_id) FROM forms), 0)
) + 1);
```

Provider IDs are captured via `LAST_INSERT_ID()` after each user insert.

### 4. Key Schema Details

- **UUIDs:** Left as NULL. OpenEMR auto-generates them via `UuidRegistry` on first FHIR API access.
- **`form_clinical_notes.clinical_notes_category`:** Must be empty string (`''`), not a category value. If set, notes route to DiagnosticReport instead of DocumentReference in FHIR.
- **`form_clinical_notes.code`:** Use `'LOINC:11506-3'` (Progress Note) for all notes.
- **`form_clinical_notes.encounter`:** Column is `varchar(255)` despite encounter being an integer everywhere else. MySQL handles implicit casting on insert.
- **`prescriptions.txDate`** and **`usage_category_title`/`request_intent_title`:** All `NOT NULL` with no defaults — must be explicitly provided (use start_date and empty strings respectively).

### 5. Linkage Chain

Each encounter requires entries in multiple tables:

```
form_encounter (id=auto, encounter=@base_enc+N)
  └─ forms (formdir='newpatient', form_id=form_encounter.id)

form_clinical_notes (form_id=@base_form_id+N, encounter=@base_enc+N)
  └─ forms (formdir='clinical_notes', form_id=@base_form_id+N)
```

The `forms` entries for `newpatient` are created via a SELECT from `form_encounter`:

```sql
INSERT INTO forms (date, encounter, form_name, form_id, pid, formdir, ...)
SELECT fe.date, fe.encounter, 'New Patient Encounter', fe.id, fe.pid, 'newpatient', ...
FROM form_encounter fe WHERE fe.pid = @new_pid;
```

### 6. Sequences Table

After inserting encounters, the `sequences` table must be updated so future OpenEMR-generated encounters don't collide:

```sql
UPDATE sequences SET id = @base_enc + 7 WHERE id < @base_enc + 7;
```

## How to Load the Data

### Local Dev

```bash
cd openemr/docker/development-easy
docker compose exec -T mysql mariadb -u openemr -popenemr openemr \
  < ../../ai-agent/scripts/create_test_patient.sql
```

### EC2 Production

```bash
# 1. Copy script to EC2
scp -i /tmp/openemr-key.pem \
  ai-agent/scripts/create_test_patient.sql \
  ec2-user@35.89.121.172:/tmp/

# 2. Run on EC2
ssh -i /tmp/openemr-key.pem ec2-user@35.89.121.172
cd /home/ec2-user/app/deploy
sudo docker compose exec -T mysql mariadb -u openemr -popenemr openemr \
  < /tmp/create_test_patient.sql
```

### Cleanup (for re-runs)

Uncomment the cleanup block at the top of the SQL script, then re-run. It deletes all related rows by patient PID lookup.

## Verification

The script includes a verification section (Section 9) that outputs row counts. Expected:

| Entity | Count |
|--------|-------|
| Providers | 2 |
| Patient | 1 |
| Conditions | 2 |
| Allergies | 1 |
| Encounters | 8 |
| Prescriptions | 5 |
| Clinical Notes | 8 |
| Forms (total) | 16 |

FHIR verification (after loading, UUIDs auto-generate on first API access):

```bash
curl -sk "https://localhost:9300/apis/default/fhir/Patient?name=Alvarez" \
  -H "Authorization: Bearer $OPENEMR_ACCESS_TOKEN"
```
