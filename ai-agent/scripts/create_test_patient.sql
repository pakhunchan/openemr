-- ============================================================================
-- Test Patient: Maria Test Alvarez
-- Scenario: Cross-specialty coordination failure (Rheumatoid Arthritis + CKD)
-- ============================================================================
--
-- Two specialists (Rheumatology + Nephrology) treating the same patient without
-- coordinating, leading to dangerous medication conflicts:
--   - Naproxen (NSAID) worsening CKD despite repeated nephrology objections
--   - Methotrexate not dose-adjusted for declining eGFR (renally cleared)
--   - 8 interleaved visits over 10 months showing progressive renal decline
--
-- Usage:
--   Local:
--     cd openemr/docker/development-easy
--     docker compose exec -T mysql mariadb -u openemr -popenemr openemr \
--       < ../../ai-agent/scripts/create_test_patient.sql
--
--   EC2:
--     scp -i /tmp/openemr-key.pem ai-agent/scripts/create_test_patient.sql \
--       ec2-user@35.89.121.172:/tmp/
--     ssh -i /tmp/openemr-key.pem ec2-user@35.89.121.172
--     cd /home/ec2-user/app/deploy
--     sudo docker compose exec -T mysql mariadb -u openemr -popenemr openemr \
--       < /tmp/create_test_patient.sql
--
-- ============================================================================

-- ============================================================================
-- CLEANUP — delete existing data so script is idempotent
-- ============================================================================
SET @del_pid = (SELECT pid FROM patient_data WHERE fname='Maria' AND lname='Alvarez' AND mname='Test');
DELETE FROM form_clinical_notes WHERE pid = @del_pid;
DELETE FROM forms WHERE pid = @del_pid;
DELETE FROM prescriptions WHERE patient_id = @del_pid;
DELETE FROM form_encounter WHERE pid = @del_pid;
DELETE FROM lists WHERE pid = @del_pid;
DELETE FROM patient_data WHERE pid = @del_pid;
DELETE FROM users WHERE username IN ('evasquez', 'dchen');

-- ============================================================================
-- Section 1: Providers
-- ============================================================================

INSERT INTO users (username, fname, lname, npi, authorized, active, specialty, title, facility_id)
VALUES ('evasquez', 'Elena', 'Vasquez', '1234567890', 1, 1, 'Rheumatology', 'Dr.', 3);
SET @rheum_id = LAST_INSERT_ID();

INSERT INTO users (username, fname, lname, npi, authorized, active, specialty, title, facility_id)
VALUES ('dchen', 'David', 'Chen', '0987654321', 1, 1, 'Nephrology', 'Dr.', 3);
SET @neph_id = LAST_INSERT_ID();

SELECT @rheum_id AS rheumatology_provider_id, @neph_id AS nephrology_provider_id;

-- ============================================================================
-- Section 2: Patient
-- ============================================================================

SET @new_pid = (SELECT COALESCE(MAX(pid), 0) + 1 FROM patient_data);

INSERT INTO patient_data (
  pid, pubpid, fname, lname, mname, DOB, sex, date,
  title, language, street, postal_code, city, state, country_code,
  phone_home, email, race, ethnicity
) VALUES (
  @new_pid, @new_pid, 'Maria', 'Alvarez', 'Test', '1974-02-15', 'Female', NOW(),
  'Ms.', 'English', '2847 Oak Valley Drive', '97201', 'Portland', 'OR', 'US',
  '503-555-0147', 'maria.alvarez@example.com', 'decline_to_specify', 'decline_to_specify'
);

SELECT @new_pid AS patient_pid;

-- ============================================================================
-- Section 3: ID Allocation
-- ============================================================================

SET @base_enc = (SELECT GREATEST(
  COALESCE((SELECT MAX(encounter) FROM form_encounter), 0),
  COALESCE((SELECT id FROM sequences LIMIT 1), 0)
) + 1);

SET @base_form_id = (SELECT GREATEST(
  COALESCE((SELECT MAX(form_id) FROM form_clinical_notes), 0),
  COALESCE((SELECT MAX(form_id) FROM forms), 0)
) + 1);

SELECT @base_enc AS base_encounter, @base_form_id AS base_form_id;

-- ============================================================================
-- Section 4: Conditions + Allergy
-- ============================================================================

INSERT INTO lists (date, type, title, begdate, diagnosis, activity, pid, user) VALUES
  ('2025-04-08', 'medical_problem', 'Rheumatoid arthritis, seropositive', '2025-04-08', 'ICD10:M05.79', 1, @new_pid, 'evasquez'),
  ('2025-05-20', 'medical_problem', 'Chronic kidney disease, stage 3',    '2025-05-20', 'ICD10:N18.3',  1, @new_pid, 'dchen');

INSERT INTO lists (date, type, title, begdate, diagnosis, activity, pid, user, severity_al, reaction) VALUES
  (NOW(), 'allergy', 'Sulfonamides', NULL, '', 1, @new_pid, 'admin', 'moderate', 'hives');

-- ============================================================================
-- Section 5: Encounters
-- ============================================================================

INSERT INTO form_encounter (date, pid, encounter, provider_id, class_code, facility_id, reason) VALUES
  ('2025-04-08 09:00:00', @new_pid, @base_enc + 0, @rheum_id, 'AMB', 3, 'RA initial evaluation'),
  ('2025-05-20 10:30:00', @new_pid, @base_enc + 1, @neph_id,  'AMB', 3, 'CKD evaluation referral'),
  ('2025-07-15 14:00:00', @new_pid, @base_enc + 2, @rheum_id, 'AMB', 3, 'RA follow-up'),
  ('2025-09-09 09:30:00', @new_pid, @base_enc + 3, @neph_id,  'AMB', 3, 'CKD follow-up'),
  ('2025-10-21 11:00:00', @new_pid, @base_enc + 4, @rheum_id, 'AMB', 3, 'RA flare evaluation'),
  ('2025-12-03 10:00:00', @new_pid, @base_enc + 5, @neph_id,  'AMB', 3, 'CKD follow-up'),
  ('2026-01-14 13:30:00', @new_pid, @base_enc + 6, @rheum_id, 'AMB', 3, 'RA follow-up'),
  ('2026-02-18 09:00:00', @new_pid, @base_enc + 7, @neph_id,  'AMB', 3, 'CKD urgent follow-up');

-- Encounter registration forms (formdir='newpatient', form_id -> form_encounter.id)
INSERT INTO forms (date, encounter, form_name, form_id, pid, formdir, authorized, user, groupname, provider_id)
SELECT fe.date, fe.encounter, 'New Patient Encounter', fe.id, fe.pid, 'newpatient', 1, 'admin', 'Default', fe.provider_id
FROM form_encounter fe
WHERE fe.pid = @new_pid;

-- ============================================================================
-- Section 6: Prescriptions
-- ============================================================================

INSERT INTO prescriptions (
  patient_id, drug, rxnorm_drugcode, provider_id, encounter, start_date,
  dosage, quantity, form, route, `interval`, unit, refills, active, medication,
  date_added, date_modified, txDate, usage_category_title, request_intent_title, note
) VALUES
  -- Methotrexate 2.5 MG (6 tabs weekly = 15mg/wk) - prescribed by Rheumatology
  (@new_pid, 'Methotrexate 2.5 MG Oral Tablet', '105586', @rheum_id, @base_enc + 0,
   '2025-04-08', '2.5', '24', 2, 1, 19, 1, 3, 1, 1,
   '2025-04-08 09:00:00', '2025-04-08 09:00:00', '2025-04-08', '', '',
   'For rheumatoid arthritis. Take 6 tablets once weekly on the same day each week. Take with food.'),

  -- Naproxen 500 MG BID - prescribed by Rheumatology (THE PROBLEM DRUG)
  (@new_pid, 'Naproxen 500 MG Oral Tablet', '849727', @rheum_id, @base_enc + 0,
   '2025-04-08', '500', '60', 2, 1, 1, 1, 3, 1, 1,
   '2025-04-08 09:00:00', '2025-04-08 09:00:00', '2025-04-08', '', '',
   'For joint pain and inflammation. Take with food to reduce stomach upset.'),

  -- Folic acid 1 MG daily - prescribed by Rheumatology
  (@new_pid, 'Folic Acid 1 MG Oral Tablet', '315966', @rheum_id, @base_enc + 0,
   '2025-04-08', '1', '30', 2, 1, 9, 1, 5, 1, 1,
   '2025-04-08 09:00:00', '2025-04-08 09:00:00', '2025-04-08', '', '',
   'Take daily to reduce methotrexate side effects.'),

  -- Lisinopril 10 MG daily - prescribed by Nephrology
  (@new_pid, 'Lisinopril 10 MG Oral Tablet', '314076', @neph_id, @base_enc + 1,
   '2025-05-20', '10', '30', 2, 1, 9, 1, 5, 1, 1,
   '2025-05-20 10:30:00', '2025-05-20 10:30:00', '2025-05-20', '', '',
   'For blood pressure and kidney protection.'),

  -- Prednisone 10 MG taper - prescribed by Rheumatology (visit 5)
  (@new_pid, 'Prednisone 10 MG Oral Tablet', '312615', @rheum_id, @base_enc + 4,
   '2025-10-21', '10', '21', 2, 1, 9, 1, 0, 1, 1,
   '2025-10-21 11:00:00', '2025-10-21 11:00:00', '2025-10-21', '', '',
   'Short taper for RA flare. 10 mg x 7 days, then 5 mg x 7 days, then 2.5 mg x 7 days, then stop.');

-- ============================================================================
-- Section 7: Clinical Notes
-- ============================================================================

-- Visit 1: Rheumatology - Initial RA diagnosis
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 0, '2025-04-08', @new_pid, @base_enc + 0, 'evasquez', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
52-year-old female presenting with 3-month history of bilateral symmetric joint pain and morning stiffness lasting over 1 hour, primarily affecting MCP and PIP joints bilaterally. RF positive, anti-CCP 156 U/mL (positive), ESR 42, CRP 3.1. Hand X-rays show early periarticular osteopenia without erosions.

Assessment:
1. Rheumatoid arthritis, seropositive - new diagnosis (M05.79)

Plan:
- Start methotrexate 2.5 mg tablets, 6 tablets once weekly (15 mg/week total)
- Start folic acid 1 mg daily (methotrexate adjunct)
- Start naproxen 500 mg twice daily for symptomatic relief
- Baseline labs ordered: CBC with differential, comprehensive metabolic panel, hepatitis B and C serologies
- Return in 6-8 weeks for reassessment and lab review
- Discussed DMARD therapy including risks, benefits, and monitoring requirements; patient agrees with plan'
);

-- Visit 2: Nephrology - CKD diagnosis, flags NSAID concern
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 1, '2025-05-20', @new_pid, @base_enc + 1, 'dchen', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
52-year-old female referred by PCP for elevated creatinine of 1.4 mg/dL found on routine labs. History of hypertension. Recently diagnosed with rheumatoid arthritis by Dr. Vasquez (Rheumatology) and started on methotrexate 15 mg weekly and naproxen 500 mg BID. No history of known kidney disease. Denies hematuria, foamy urine, or edema. No NSAID use prior to rheumatology visit.

Labs: Creatinine 1.4, BUN 24, eGFR 52 mL/min/1.73m2. Urinalysis with trace protein. UACR 32 mg/g.

Assessment:
1. Chronic kidney disease, stage 3a - new diagnosis (N18.3). eGFR 52 mL/min/1.73m2.
2. Hypertension - suboptimally controlled, BP 142/88 today.

Plan:
- Start lisinopril 10 mg daily for renoprotection and blood pressure control
- CONCERN: Patient is currently on naproxen 500 mg BID prescribed by rheumatology. NSAIDs are nephrotoxic and contraindicated in CKD as they reduce renal blood flow and accelerate kidney damage. Recommend discontinuation of naproxen. Will send communication to rheumatology regarding this concern.
- NOTE: Methotrexate is renally cleared. At current eGFR of 52 this is borderline acceptable but requires close monitoring. If eGFR declines below 45, dose adjustment will be necessary.
- Renal panel and urinalysis in 6 weeks
- Follow-up in 3-4 months'
);

-- Visit 3: Rheumatology - RA improving, continues all meds, no CKD awareness
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 2, '2025-07-15', @new_pid, @base_enc + 2, 'evasquez', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up for rheumatoid arthritis diagnosed 3 months ago. Patient reports significant improvement in joint swelling and morning stiffness since starting methotrexate. Morning stiffness reduced from over 60 minutes to approximately 30 minutes. Tolerating medications well. No mouth sores, no nausea, no hair thinning. Naproxen providing good pain relief.

Labs: CBC within normal limits. AST 28, ALT 32 - normal. Creatinine not checked at this visit.

Assessment:
1. Rheumatoid arthritis, seropositive (M05.79) - improving on current DMARD regimen

Plan:
- Continue methotrexate 15 mg weekly - good response
- Continue folic acid 1 mg daily
- Continue naproxen 500 mg BID - effective for residual pain
- Repeat CBC and hepatic panel in 8 weeks
- Follow-up in 3 months'
);

-- Visit 4: Nephrology - eGFR dropping, urges NSAID cessation
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 3, '2025-09-09', @new_pid, @base_enc + 3, 'dchen', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up for CKD stage 3a. Repeat labs show creatinine has risen to 1.6 mg/dL, eGFR now 45 mL/min/1.73m2, down from 52 at initial visit 4 months ago. Patient confirms she is still taking naproxen 500 mg BID as prescribed by rheumatology. She states she mentioned the kidney concern to her rheumatologist but was told to continue the naproxen for joint pain control. BP 138/82 on lisinopril 10 mg. UACR has increased to 45 mg/g.

Assessment:
1. CKD stage 3b - PROGRESSING. eGFR declined from 52 to 45 over 4 months. This rate of decline is concerning and exceeds expected trajectory.
2. Hypertension - improved on lisinopril but not yet at goal.

Plan:
- The rate of eGFR decline is alarming and likely accelerated by ongoing NSAID use
- STRONGLY recommend immediate discontinuation of naproxen. Patient states rheumatologist has not changed this medication despite our previous communication
- Methotrexate dose should be reassessed by rheumatology given declining renal function. At eGFR 45, the current 15 mg/week dose approaches the threshold where dose reduction is recommended to prevent accumulation and toxicity
- Increase lisinopril to 20 mg daily for better renoprotection
- Recheck renal panel in 6 weeks
- Will attempt again to contact rheumatology office directly regarding urgent medication concerns'
);

-- Visit 5: Rheumatology - RA flare, adds prednisone, continues naproxen, no CKD awareness
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 4, '2025-10-21', @new_pid, @base_enc + 4, 'evasquez', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Patient presenting with rheumatoid arthritis flare over the past 2 weeks. Reports increased swelling in bilateral MCP joints, wrists, and right knee. Morning stiffness has increased to approximately 90 minutes. Having difficulty with grip strength and daily activities. DAS28-CRP calculated at 4.8, indicating moderate to high disease activity.

Labs: CBC normal. AST 30, ALT 34 - normal. ESR 38, CRP 2.8 - elevated.

Assessment:
1. Rheumatoid arthritis, seropositive (M05.79) - flare with moderate-high disease activity despite methotrexate monotherapy

Plan:
- Add prednisone 10 mg daily as bridge therapy: 10 mg x 7 days, then 5 mg x 7 days, then 2.5 mg x 7 days, then discontinue
- Continue methotrexate 15 mg weekly
- Continue naproxen 500 mg BID - patient depends on this for daily pain management
- Continue folic acid 1 mg daily
- Considering addition of biologic DMARD (adalimumab or etanercept) if disease activity remains elevated after prednisone taper
- Follow-up in 8 weeks to reassess disease activity and discuss biologic initiation'
);

-- Visit 6: Nephrology - eGFR worse, documents ongoing naproxen, strongly recommends discontinuation
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 5, '2025-12-03', @new_pid, @base_enc + 5, 'dchen', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up CKD. Labs show continued decline in renal function. Creatinine now 1.9 mg/dL, eGFR 38 mL/min/1.73m2, down from 45 in September. Patient confirms she is STILL taking naproxen 500 mg BID. She reports her rheumatologist has not made any medication changes and recently added a prednisone taper for an arthritis flare. BP 132/78 on lisinopril 20 mg. UACR has increased to 68 mg/g, indicating worsening proteinuria.

Assessment:
1. CKD stage 3b - accelerating decline. eGFR trajectory: 52 (May) to 45 (Sep) to 38 (Dec) over 7 months. This represents a loss of approximately 24 mL/min/year, far exceeding the normal age-related decline of 1 mL/min/year.
2. Hypertension - improved on increased lisinopril dose.

Plan:
- Accelerating eGFR decline is very concerning. The pattern strongly suggests NSAID-mediated nephrotoxicity superimposed on underlying CKD progression
- Patient MUST discontinue naproxen immediately. Explained to patient that continued NSAID use at this level of kidney function risks progression to Stage 4 CKD and potential need for dialysis in the future
- Methotrexate at 15 mg/week with eGFR of 38 poses significant risk of drug accumulation and toxicity. Recommended dose reduction to 10 mg/week or less. Methotrexate clearance is substantially impaired below eGFR 45
- DOCUMENTATION NOTE: This is the third visit at which I have recommended NSAID cessation. Previous letter to rheumatology (June 2025) and phone call attempt (September 2025) have not resulted in medication changes
- Added potassium monitoring given lisinopril dose increase with declining GFR
- Recheck renal panel in 4 weeks
- Follow-up in 6 weeks'
);

-- Visit 7: Rheumatology - continues same meds, no renal awareness
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 6, '2026-01-14', @new_pid, @base_enc + 6, 'evasquez', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up rheumatoid arthritis. Prednisone taper completed 3 weeks ago. Patient reports moderate improvement following the taper, though still experiencing morning stiffness of approximately 45 minutes and intermittent swelling in bilateral MCPs. Grip strength has improved somewhat. Methotrexate labs are reassuring.

Labs: CBC within normal limits. AST 26, ALT 30 - normal. CRP 1.8 - mildly elevated.

Assessment:
1. Rheumatoid arthritis, seropositive (M05.79) - partially controlled on methotrexate, post-flare

Plan:
- Continue methotrexate 15 mg weekly - maintaining current dose
- Continue naproxen 500 mg BID for ongoing pain management
- Continue folic acid 1 mg daily
- If symptoms worsen or disease activity remains elevated at next visit, will initiate biologic therapy
- Repeat labs including CBC, CMP, and inflammatory markers in 6 weeks
- Follow-up in 5 weeks'
);

-- Visit 8: Nephrology - accelerating decline, requests urgent rheumatology communication
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 7, '2026-02-18', @new_pid, @base_enc + 7, 'dchen', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Urgent follow-up for accelerating CKD. Labs show creatinine 2.1 mg/dL, eGFR 34 mL/min/1.73m2. Patient remains on naproxen 500 mg BID and methotrexate 15 mg weekly as prescribed by rheumatology. eGFR has declined from 52 to 34 over 9 months, representing an alarming rate of kidney function loss. BP 130/76 on lisinopril 20 mg. UACR 82 mg/g. Patient reports new onset fatigue over the past 3 weeks and mild intermittent nausea, which may represent early methotrexate toxicity given substantially impaired renal clearance.

Assessment:
1. CKD stage 3b approaching stage 4 - rapidly progressive decline (N18.3). eGFR trajectory: 52 to 45 to 38 to 34 over 9 months. At this rate, patient will reach Stage 4 CKD (eGFR below 30) within 2-3 months.
2. Possible early methotrexate toxicity secondary to impaired renal clearance. Symptoms of fatigue and nausea are consistent with methotrexate accumulation.

Plan:
- THIS IS AN URGENT CLINICAL SITUATION requiring immediate cross-specialty coordination
- Naproxen MUST be discontinued immediately. Continued NSAID use with eGFR of 34 is contraindicated and is a major contributor to accelerating renal decline
- Methotrexate MUST be dose-reduced or held. At eGFR 34, standard dosing of 15 mg/week will lead to significant drug accumulation with risk of myelosuppression, hepatotoxicity, and mucositis. Recommended maximum dose at this GFR is 7.5 mg/week or less
- Requesting URGENT communication with Dr. Vasquez in rheumatology to coordinate immediate medication changes
- Alternative pain management strategies must be discussed: acetaminophen for mild-moderate pain, topical NSAIDs with minimal systemic absorption, or consideration of biologic therapy which does not have renal clearance concerns
- Ordered CBC with differential to evaluate for early myelosuppression
- Ordered folate level
- Recheck renal panel in 2 weeks
- Follow-up in 4 weeks, sooner if symptoms worsen
- If unable to reach rheumatology within 48 hours, will escalate through department chair'
);

-- Clinical notes form links (formdir='clinical_notes', form_id -> form_clinical_notes.form_id)
INSERT INTO forms (date, encounter, form_name, form_id, pid, formdir, authorized, user, groupname, provider_id) VALUES
  ('2025-04-08 09:00:00', @base_enc + 0, 'Clinical Notes', @base_form_id + 0, @new_pid, 'clinical_notes', 1, 'evasquez', 'Default', @rheum_id),
  ('2025-05-20 10:30:00', @base_enc + 1, 'Clinical Notes', @base_form_id + 1, @new_pid, 'clinical_notes', 1, 'dchen',    'Default', @neph_id),
  ('2025-07-15 14:00:00', @base_enc + 2, 'Clinical Notes', @base_form_id + 2, @new_pid, 'clinical_notes', 1, 'evasquez', 'Default', @rheum_id),
  ('2025-09-09 09:30:00', @base_enc + 3, 'Clinical Notes', @base_form_id + 3, @new_pid, 'clinical_notes', 1, 'dchen',    'Default', @neph_id),
  ('2025-10-21 11:00:00', @base_enc + 4, 'Clinical Notes', @base_form_id + 4, @new_pid, 'clinical_notes', 1, 'evasquez', 'Default', @rheum_id),
  ('2025-12-03 10:00:00', @base_enc + 5, 'Clinical Notes', @base_form_id + 5, @new_pid, 'clinical_notes', 1, 'dchen',    'Default', @neph_id),
  ('2026-01-14 13:30:00', @base_enc + 6, 'Clinical Notes', @base_form_id + 6, @new_pid, 'clinical_notes', 1, 'evasquez', 'Default', @rheum_id),
  ('2026-02-18 09:00:00', @base_enc + 7, 'Clinical Notes', @base_form_id + 7, @new_pid, 'clinical_notes', 1, 'dchen',    'Default', @neph_id);

-- ============================================================================
-- Section 8: Fix form_id linkage
-- ============================================================================
-- Stock OpenEMR expects a self-referential pattern for clinical_notes:
--   forms.form_id = forms.id = form_clinical_notes.form_id
-- FHIR search() aliases forms.id AS form_id and JOINs on form_clinical_notes.form_id
-- UI getClinicalNotesForPatientForm() queries WHERE form_clinical_notes.form_id = forms.form_id
-- Both work when all three values are the same number (forms.id).
-- Fix 1: form_clinical_notes.form_id = forms.id
UPDATE form_clinical_notes fcn
JOIN forms f
  ON f.form_id = fcn.form_id
  AND f.pid = fcn.pid
  AND f.formdir = 'clinical_notes'
SET fcn.form_id = f.id
WHERE fcn.pid = @new_pid;

-- Fix 2: forms.form_id = forms.id (self-referential)
UPDATE forms SET form_id = id
WHERE formdir = 'clinical_notes' AND pid = @new_pid;

-- ============================================================================
-- Section 9: Sequence Update
-- ============================================================================

UPDATE sequences SET id = @base_enc + 7 WHERE id < @base_enc + 7;

-- ============================================================================
-- Section 10: Verification
-- ============================================================================

SELECT '--- Verification ---' AS '';

SELECT 'Providers' AS entity, COUNT(*) AS count
FROM users WHERE username IN ('evasquez', 'dchen');

SELECT 'Patient' AS entity, COUNT(*) AS count
FROM patient_data WHERE fname = 'Maria' AND lname = 'Alvarez' AND mname = 'Test';

SELECT 'Conditions' AS entity, COUNT(*) AS count
FROM lists WHERE pid = @new_pid AND type = 'medical_problem';

SELECT 'Allergies' AS entity, COUNT(*) AS count
FROM lists WHERE pid = @new_pid AND type = 'allergy';

SELECT 'Encounters' AS entity, COUNT(*) AS count
FROM form_encounter WHERE pid = @new_pid;

SELECT 'Prescriptions' AS entity, COUNT(*) AS count
FROM prescriptions WHERE patient_id = @new_pid;

SELECT 'Clinical Notes' AS entity, COUNT(*) AS count
FROM form_clinical_notes WHERE pid = @new_pid;

SELECT 'Forms (total)' AS entity, COUNT(*) AS count
FROM forms WHERE pid = @new_pid;

SELECT 'Sequences' AS entity, id AS current_value
FROM sequences;
