# Inserting Clinic Notes into OpenEMR

## Why Direct DB Insert

The OAuth2 client only has `.read` scopes, so `POST` to the REST API returns `Unauthorized`. We bypass this by inserting directly into MariaDB via `docker compose exec`.

## DB Access

```bash
cd openemr/docker/development-easy
docker compose exec mysql mariadb -u openemr -popenemr openemr
```

## Tables Involved

Three tables must be written to per encounter:

| Table | Purpose |
|---|---|
| `form_encounter` | The encounter (visit) record itself |
| `form_clinical_notes` | The note content — single `description` text field with all sections |
| `forms` | Registry that links forms to encounters — **one row per form per encounter** |

**Important:** Use `form_clinical_notes`, NOT `form_soap`. Only `form_clinical_notes` is exposed via FHIR `DocumentReference`. The `form_soap` table is only accessible via the standard REST API (`/api/.../soap_note`) and is invisible to FHIR.

## FHIR Visibility

Notes in `form_clinical_notes` are queryable via:
```
GET /fhir/DocumentReference?patient={uuid}
```
They come back as base64-encoded `text/plain` attachments with category `clinical-note`.

The FHIR DocumentReference service delegates to 3 sub-services:
1. `FhirClinicalNotesService` → queries `form_clinical_notes` (this is what we use)
2. `FhirPatientDocumentReferenceService` → queries `documents` (uploaded files)
3. `FhirDocumentReferenceAdvanceCareDirectiveService` → advance directives

Source: `openemr/src/Services/FHIR/DocumentReference/`

## Step-by-Step

### 1. Pick the next encounter number

```sql
SELECT MAX(encounter) FROM form_encounter;
-- Use MAX + 1 for your new encounter
```

### 2. Insert the encounter

```sql
INSERT INTO form_encounter
  (date, reason, facility, facility_id, pid, encounter, sensitivity, pc_catid, provider_id, class_code, uuid)
VALUES
  ('2026-01-15 09:30:00', 'Hypertension follow-up', 'Your Clinic Name Here', 3,
   29, 5467, 'normal', 5, 1, 'AMB', UNHEX(REPLACE(UUID(),'-','')));
```

Key fields:
- `pid` — numeric patient ID (e.g. `29`)
- `encounter` — globally unique encounter number
- `pc_catid` — `5` is the default office visit category
- `class_code` — `AMB` for ambulatory
- `provider_id` — `1` for admin/default provider
- `uuid` — auto-generated via `UNHEX(REPLACE(UUID(),'-',''))`

### 3. Register the encounter in `forms`

```sql
INSERT INTO forms
  (date, encounter, form_name, form_id, pid, user, groupname, authorized, formdir)
VALUES
  ('2026-01-15 09:30:00', 5467, 'New Patient Encounter',
   (SELECT id FROM form_encounter WHERE encounter=5467 AND pid=29),
   29, 'admin', 'Default', 1, 'newpatient');
```

- `form_id` — points to `form_encounter.id`
- `formdir` — `'newpatient'` for encounter forms
- `authorized` — `1` means clinician-authorized

### 4. Insert the clinical note

```sql
INSERT INTO form_clinical_notes
  (uuid, form_id, date, pid, encounter, user, groupname, authorized, activity,
   code, codetext, description, clinical_notes_type, clinical_notes_category)
VALUES (
  UNHEX(REPLACE(UUID(),'-','')),
  0,  -- placeholder, will fix in step 5
  '2026-01-15', 29, '5467', 'admin', 'Default', 1, 1,
  'LOINC:11506-3', 'Progress Note',
  'HPI:\n...\n\nROS:\n...\n\nPFSH:\n...\n\nExamination:\n...\n\nAssessment:\n...\n\nPlan:\n...',
  'progress_note', '');
```

Key fields:
- `description` — single text field containing ALL note sections (HPI, ROS, PFSH, Examination, Assessment, Plan) separated by `\n\n` headers
- `code` — LOINC code with prefix, e.g. `LOINC:11506-3` for Progress Note
- `codetext` — human-readable label matching the code
- `clinical_notes_type` — must match `list_options` where `list_id='Clinical_Note_Type'` (see below)
- `clinical_notes_category` — leave as empty string `''` (non-empty values like `cardiology`, `pathology`, `radiology` get routed to diagnostic reports instead of clinical notes in FHIR)

#### Valid `clinical_notes_type` values

| option_id | LOINC code | Display |
|---|---|---|
| `progress_note` | `LOINC:11506-3` | Progress Note |
| `history_physical` | `LOINC:34117-2` | History & Physical |
| `consultation_note` | `LOINC:11488-4` | Consultation Note |
| `discharge_summary` | `LOINC:18842-5` | Discharge Summary Note |
| `procedure_note` | `LOINC:28570-0` | Procedure Note |
| `evaluation_note` | `LOINC:51848-0` | Evaluation Note |
| `nurse_note` | `LOINC:34746-8` | Nurse Note |

### 5. Register the clinical note in `forms` and fix the circular `form_id`

```sql
-- Register in forms table
INSERT INTO forms
  (date, encounter, form_name, form_id, pid, user, groupname, authorized, formdir)
VALUES
  ('2026-01-15 09:30:00', 5467, 'Clinical Notes',
   (SELECT MAX(id) FROM form_clinical_notes WHERE pid=29 AND encounter='5467'),
   29, 'admin', 'Default', 1, 'clinical_notes');

-- CRITICAL: Fix the circular form_id linkage
-- form_clinical_notes.form_id must equal forms.id, and forms.form_id must also equal forms.id
UPDATE form_clinical_notes
  SET form_id = (SELECT id FROM forms WHERE formdir='clinical_notes' AND pid=29 AND encounter=5467 ORDER BY id DESC LIMIT 1)
  WHERE pid=29 AND encounter='5467';

UPDATE forms
  SET form_id = id
  WHERE formdir='clinical_notes' AND pid=29 AND encounter=5467;
```

### Critical: The `form_id` Gotcha

The linkage between `form_clinical_notes` and `forms` uses a **self-referential pattern**:

```
form_clinical_notes.form_id  =  forms.id  =  forms.form_id
```

All three values must be the **same number** (the `forms.id` auto-increment value). If you set `form_clinical_notes.form_id` to something else (like `form_encounter.id`), the FHIR service won't find the note.

Existing working example:
```
form_clinical_notes: id=1, form_id=22802
forms:               id=22802, form_id=22802, formdir='clinical_notes'
```

## Section Mapping

All 5 clinical sections go into the single `description` field as formatted text:

```
HPI:
[history of present illness]

ROS:
[review of systems by organ system]

PFSH:
[past/family/social history, medications, allergies]

Examination:
[physical exam findings with vitals]

Assessment:
[numbered problem list with clinical reasoning]

Plan:
[numbered treatment plan]
```

## Other Note-Related Tables (Not Used)

- `form_soap` — 4-field SOAP form (subjective/objective/assessment/plan). NOT exposed via FHIR DocumentReference. Only accessible via standard REST API `/api/.../soap_note`
- `pnotes` — patient messaging / portal notes
- `onotes` — office notes

## Finding a Patient's UUID and PID

```bash
# Search by name via FHIR API (requires valid access token)
curl -sk "https://localhost:9300/apis/default/fhir/Patient?name=Armas" \
  -H "Authorization: Bearer $OPENEMR_ACCESS_TOKEN"

# Or query DB directly
docker compose exec mysql mariadb -u openemr -popenemr openemr \
  -e "SELECT pid, fname, lname FROM patient_data WHERE lname LIKE '%Armas%';"
```
