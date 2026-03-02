-- ============================================================================
-- Test Patient: Sofia Test Acosta
-- Scenario: Cross-specialty coordination failure (SLE + Interstitial Lung Disease)
-- ============================================================================
--
-- Two specialists (Rheumatology + Pulmonology) treating the same patient
-- without coordinating, leading to a life-threatening diagnostic and
-- therapeutic conflict:
--   - Heavy immunosuppression (prednisone + mycophenolate) for SLE causes
--     opportunistic PJP pneumonia that mimics ILD progression and SLE flare
--   - Rheumatology interprets worsening symptoms as autoimmune flare and
--     considers INCREASING immunosuppression — the exact wrong move
--   - Pulmonology suspects infection but can't get rheumatology to reduce meds
--   - 8 interleaved visits over 11 months with escalating diagnostic confusion
--
-- Usage:
--   Local:
--     cd openemr/docker/development-easy
--     docker compose exec -T mysql mariadb -u openemr -popenemr openemr \
--       < ../../ai-agent/scripts/create_test_patient_sle.sql
--
--   EC2:
--     scp -i /tmp/openemr-key.pem ai-agent/scripts/create_test_patient_sle.sql \
--       ec2-user@35.89.121.172:/tmp/
--     ssh -i /tmp/openemr-key.pem ec2-user@35.89.121.172
--     cd /home/ec2-user/app/deploy
--     sudo docker compose exec -T mysql mariadb -u openemr -popenemr openemr \
--       < /tmp/create_test_patient_sle.sql
--
-- ============================================================================

-- ============================================================================
-- CLEANUP — delete existing data so script is idempotent
-- ============================================================================
SET @del_pid = (SELECT pid FROM patient_data WHERE fname='Sofia' AND lname='Acosta' AND mname='Test');
DELETE FROM form_clinical_notes WHERE pid = @del_pid;
DELETE FROM forms WHERE pid = @del_pid;
DELETE FROM prescriptions WHERE patient_id = @del_pid;
DELETE FROM form_encounter WHERE pid = @del_pid;
DELETE FROM lists WHERE pid = @del_pid;
DELETE FROM patient_data WHERE pid = @del_pid;
DELETE FROM users WHERE username IN ('akim', 'twright');

-- ============================================================================
-- Section 1: Providers
-- ============================================================================

INSERT INTO users (username, fname, lname, npi, authorized, active, specialty, title, facility_id)
VALUES ('akim', 'Angela', 'Kim', '4455667788', 1, 1, 'Rheumatology', 'Dr.', 3);
SET @rheum_id = LAST_INSERT_ID();

INSERT INTO users (username, fname, lname, npi, authorized, active, specialty, title, facility_id)
VALUES ('twright', 'Thomas', 'Wright', '8877665544', 1, 1, 'Pulmonology', 'Dr.', 3);
SET @pulm_id = LAST_INSERT_ID();

SELECT @rheum_id AS rheumatology_provider_id, @pulm_id AS pulmonology_provider_id;

-- ============================================================================
-- Section 2: Patient
-- ============================================================================

SET @new_pid = (SELECT COALESCE(MAX(pid), 0) + 1 FROM patient_data);

INSERT INTO patient_data (
  pid, pubpid, fname, lname, mname, DOB, sex, date,
  title, language, street, postal_code, city, state, country_code,
  phone_home, email, race, ethnicity
) VALUES (
  @new_pid, @new_pid, 'Sofia', 'Acosta', 'Test', '1978-12-10', 'Female', NOW(),
  'Ms.', 'English', '9105 Hawthorn Drive', '97219', 'Portland', 'OR', 'US',
  '503-555-0631', 'sofia.ellis@example.com', 'decline_to_specify', 'decline_to_specify'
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
  ('2025-04-03', 'medical_problem', 'Systemic lupus erythematosus', '2025-04-03', 'ICD10:M32.10', 1, @new_pid, 'akim'),
  ('2025-05-15', 'medical_problem', 'Interstitial lung disease',    '2025-05-15', 'ICD10:J84.9',  1, @new_pid, 'twright');

INSERT INTO lists (date, type, title, begdate, diagnosis, activity, pid, user, severity_al, reaction) VALUES
  (NOW(), 'allergy', 'Aspirin', NULL, '', 1, @new_pid, 'admin', 'severe', 'angioedema');

-- ============================================================================
-- Section 5: Encounters
-- ============================================================================

INSERT INTO form_encounter (date, pid, encounter, provider_id, class_code, facility_id, reason) VALUES
  ('2025-04-03 09:00:00', @new_pid, @base_enc + 0, @rheum_id, 'AMB', 3, 'SLE flare evaluation'),
  ('2025-05-15 10:30:00', @new_pid, @base_enc + 1, @pulm_id,  'AMB', 3, 'Dyspnea evaluation'),
  ('2025-07-01 14:00:00', @new_pid, @base_enc + 2, @rheum_id, 'AMB', 3, 'SLE follow-up'),
  ('2025-08-26 09:30:00', @new_pid, @base_enc + 3, @pulm_id,  'AMB', 3, 'ILD follow-up'),
  ('2025-10-14 11:00:00', @new_pid, @base_enc + 4, @rheum_id, 'AMB', 3, 'SLE follow-up'),
  ('2025-12-02 10:00:00', @new_pid, @base_enc + 5, @pulm_id,  'AMB', 3, 'ILD follow-up and new symptoms'),
  ('2026-01-20 13:30:00', @new_pid, @base_enc + 6, @rheum_id, 'AMB', 3, 'SLE worsening evaluation'),
  ('2026-02-24 09:00:00', @new_pid, @base_enc + 7, @pulm_id,  'AMB', 3, 'Bronchoscopy results and urgent coordination');

-- Encounter registration forms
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
  -- Prednisone 20 MG (high-dose for SLE flare, 2 tablets daily = 40 mg) - prescribed by Rheumatology
  (@new_pid, 'Prednisone 20 MG Oral Tablet', '312615', @rheum_id, @base_enc + 0,
   '2025-04-03', '20', '120', 2, 1, 1, 1, 3, 1, 1,
   '2025-04-03 09:00:00', '2025-04-03 09:00:00', '2025-04-03', '', '',
   'For SLE flare. Take 2 tablets daily (40 mg total) for 4 weeks, then begin slow taper per rheumatology instructions.'),

  -- Mycophenolate mofetil 1000 MG BID (THE PROBLEM DRUG) - prescribed by Rheumatology
  (@new_pid, 'Mycophenolate Mofetil 500 MG Oral Tablet', '200060', @rheum_id, @base_enc + 0,
   '2025-04-03', '500', '120', 2, 1, 1, 1, 5, 1, 1,
   '2025-04-03 09:00:00', '2025-04-03 09:00:00', '2025-04-03', '', '',
   'Immunosuppressant for SLE. Take 2 tablets (1000 mg) twice daily. Monitor CBC and renal function. Avoid pregnancy - teratogenic.'),

  -- Hydroxychloroquine 200 MG BID - prescribed by Rheumatology
  (@new_pid, 'Hydroxychloroquine Sulfate 200 MG Oral Tablet', '979092', @rheum_id, @base_enc + 0,
   '2025-04-03', '200', '60', 2, 1, 1, 1, 5, 1, 1,
   '2025-04-03 09:00:00', '2025-04-03 09:00:00', '2025-04-03', '', '',
   'Baseline SLE maintenance therapy. Annual eye exam recommended for retinal toxicity screening.'),

  -- Nintedanib 150 MG BID - prescribed by Pulmonology (visit 2)
  (@new_pid, 'Nintedanib 150 MG Oral Capsule', '1592750', @pulm_id, @base_enc + 1,
   '2025-05-15', '150', '60', 2, 1, 1, 1, 5, 1, 1,
   '2025-05-15 10:30:00', '2025-05-15 10:30:00', '2025-05-15', '', '',
   'Antifibrotic therapy for interstitial lung disease. Take with food to reduce GI side effects. Monitor LFTs monthly for first 3 months.'),

  -- TMP-SMX DS daily (PJP prophylaxis) - prescribed by Pulmonology (visit 4)
  (@new_pid, 'Sulfamethoxazole 800 MG / Trimethoprim 160 MG Oral Tablet', '198335', @pulm_id, @base_enc + 3,
   '2025-08-26', '800-160', '30', 2, 1, 9, 1, 5, 1, 1,
   '2025-08-26 09:30:00', '2025-08-26 09:30:00', '2025-08-26', '', '',
   'PJP prophylaxis given immunosuppressive therapy (high-dose corticosteroids + mycophenolate). Take daily.');

-- ============================================================================
-- Section 7: Clinical Notes
-- ============================================================================

-- Visit 1: Rheumatology - SLE flare, start aggressive immunosuppression
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 0, '2025-04-03', @new_pid, @base_enc + 0, 'akim', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
47-year-old female presenting with SLE flare. Known SLE diagnosed 5 years ago, previously well-controlled on hydroxychloroquine alone. Over the past 6 weeks, progressive symptoms: new malar rash, bilateral arthritis (wrists, MCPs, knees), oral ulcers, fatigue, and low-grade fevers to 100.4F. Unintentional 6-pound weight loss. No pleuritic chest pain or shortness of breath at this time. ALLERGY: Aspirin (angioedema - severe).

Labs: dsDNA antibodies 1:320 (positive, rising from 1:80 at last check), complement C3 52 (low, reference 90-180), C4 8 (low, reference 10-40). ESR 58, CRP 2.4. CBC: WBC 3.2 (mild leukopenia), hemoglobin 11.4, platelets 142K. Creatinine 0.9, urinalysis with 1+ protein. UACR 120 mg/g (elevated - possible lupus nephritis developing).

Assessment:
1. Systemic lupus erythematosus, active flare (M32.10) - multi-organ involvement: mucocutaneous, musculoskeletal, hematologic, possible early renal. Rising dsDNA with low complements confirms active disease

Plan:
- Start prednisone 40 mg daily for aggressive flare suppression. Plan for slow taper beginning at 4 weeks: 40 mg x 4 weeks, then reduce by 10 mg every 2 weeks
- Start mycophenolate mofetil 500 mg BID, titrate to 1000 mg BID over 2 weeks. For steroid-sparing immunosuppression and possible early nephritis
- Continue hydroxychloroquine 200 mg BID - cornerstone of SLE therapy, never discontinue
- Renal biopsy may be needed if proteinuria worsens - monitoring UACR closely
- Labs in 2 weeks: CBC, CMP, C3/C4, dsDNA, urinalysis
- Vaccinations should be updated given planned immunosuppression (pneumococcal, influenza)
- Follow-up in 6 weeks to reassess flare activity and begin steroid taper'
);

-- Visit 2: Pulmonology - New dyspnea, diagnose ILD, start nintedanib
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 1, '2025-05-15', @new_pid, @base_enc + 1, 'twright', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
47-year-old female referred for evaluation of progressive exertional dyspnea over the past 2-3 months. Known SLE, currently being treated with high-dose prednisone (40 mg daily) and mycophenolate mofetil (1000 mg BID) by rheumatology for an active flare. Also on hydroxychloroquine. Denies cough or hemoptysis. No orthopnea or PND. Dyspnea now occurs with one flight of stairs, previously able to walk several blocks without difficulty. Non-smoker. Aspirin allergy (angioedema).

PFTs: FVC 68% predicted (reduced), FEV1 72% predicted, FEV1/FVC 0.82 (preserved ratio - restrictive pattern). DLCO 58% predicted (reduced).

HRCT chest: Bilateral peripheral ground-glass opacities predominantly in lower lobes with early reticulation. No honeycombing. No pleural effusions. No lymphadenopathy.

Labs: CBC: WBC 5.8, hemoglobin 11.2. SpO2 96% at rest, 91% with ambulation.

Assessment:
1. Interstitial lung disease (J84.9) - new diagnosis. HRCT pattern and PFT findings consistent with NSIP (nonspecific interstitial pneumonia), which is the most common ILD pattern associated with connective tissue disease. Differential includes lupus-associated ILD, drug-induced pneumonitis (mycophenolate is rare cause), or independent ILD
2. SLE on aggressive immunosuppression - noted

Plan:
- Start nintedanib 150 mg BID - antifibrotic therapy to slow ILD progression
- Given degree of immunosuppression (prednisone 40 mg + mycophenolate), patient is at elevated risk for opportunistic pulmonary infections, particularly PJP. Will need to distinguish infection from ILD progression at follow-up visits
- Baseline 6-minute walk test performed today: 380 meters with desaturation to 88%
- Supplemental oxygen for exertion if SpO2 drops below 88%
- LFTs monthly for 3 months (nintedanib hepatotoxicity monitoring)
- Follow-up PFTs in 3 months to assess trajectory
- Follow-up in 3-4 months'
);

-- Visit 3: Rheumatology - SLE improving, tapers prednisone, increases mycophenolate
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 2, '2025-07-01', @new_pid, @base_enc + 2, 'akim', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up SLE flare management. Patient reports significant improvement: malar rash fading, joint pain reduced, oral ulcers healed. Fatigue still present but improved from baseline. No new organ involvement symptoms. Has been tapering prednisone per protocol, currently at 30 mg daily. Tolerating mycophenolate well, no GI side effects. Reports some new shortness of breath with exertion but attributes it to deconditioning.

Labs: dsDNA 1:160 (declining from 1:320), C3 68 (improving), C4 12 (still low but improving). ESR 32 (improved). CBC: WBC 4.1, hemoglobin 11.6. Creatinine 0.9, UACR 85 mg/g (slightly improved from 120).

Assessment:
1. SLE (M32.10) - flare improving on current immunosuppressive regimen. Serologic markers trending favorably. Proteinuria improving - renal biopsy deferred for now

Plan:
- Taper prednisone from 30 mg to 20 mg daily. Plan: 20 mg x 2 weeks, then 15 mg, with goal of reaching 10 mg maintenance by September
- INCREASE mycophenolate to 1500 mg BID (from 1000 mg BID) for more effective steroid-sparing. This will allow continued prednisone taper while maintaining disease control
- Continue hydroxychloroquine 200 mg BID
- The shortness of breath may be SLE-related serositis or deconditioning. Will monitor. If worsening, may need pulmonary evaluation
- Repeat labs in 4 weeks: CBC, CMP, C3/C4, dsDNA, urinalysis
- Follow-up in 8 weeks'
);

-- Visit 4: Pulmonology - PFTs worse, new cough, infection vs ILD progression
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 3, '2025-08-26', @new_pid, @base_enc + 3, 'twright', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up for ILD. Patient reports worsening dyspnea - now short of breath walking across parking lots. New dry cough for past 3 weeks. Low-grade fever to 100.2F intermittently. Currently on prednisone 20 mg daily (tapered from 40 mg per rheumatology) and mycophenolate 1500 mg BID (recently INCREASED by rheumatology). Also on hydroxychloroquine and nintedanib. Aspirin allergy.

PFTs: FVC 62% predicted (declined from 68%), DLCO 52% predicted (declined from 58%). Both declining despite 3 months of nintedanib.

CT chest: Previous ground-glass opacities are slightly more extensive. NEW: small area of consolidation in right lower lobe (1.5 cm) and mild bilateral pleural thickening. These findings could represent ILD progression, infection (particularly concerning given immunosuppression level), or SLE-related pulmonary involvement.

Labs: WBC 6.2, hemoglobin 11.0, platelets 138K. CRP 3.8 (elevated). LDH 280 (elevated). SpO2 94% at rest, 86% with ambulation.

Assessment:
1. ILD with worsening PFTs and imaging - concerning for disease progression despite antifibrotic therapy
2. CONCERN FOR INFECTION: New consolidation, low-grade fever, and elevated LDH in a patient on prednisone 20 mg + mycophenolate 1500 mg BID. This level of immunosuppression places her at high risk for opportunistic infections including PJP, fungal, and atypical mycobacteria. The new consolidation could represent PJP or other opportunistic process rather than ILD progression
3. Cannot reliably distinguish infection from ILD progression from SLE lung involvement on imaging alone

Plan:
- Start TMP-SMX DS daily for PJP prophylaxis - should have been initiated earlier given the degree of immunosuppression. This is both prophylactic and empirically therapeutic
- Sputum cultures ordered: bacterial, fungal, AFB
- Beta-D-glucan and serum LDH for PJP screening
- Concerned about the level of immunosuppression. Rheumatology recently INCREASED mycophenolate to 1500 mg BID while patient has worsening pulmonary status. The escalation of immunosuppression makes it increasingly difficult to determine if lung changes are from disease progression or infection
- If no improvement in 4 weeks, bronchoscopy with BAL will be necessary for definitive diagnosis
- Increase supplemental oxygen: 2L nasal cannula with exertion
- Continue nintedanib
- Follow-up in 6 weeks or sooner if fever worsens'
);

-- Visit 5: Rheumatology - SLE labs improving, continues immunosuppression, dismisses cough
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 4, '2025-10-14', @new_pid, @base_enc + 4, 'akim', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up SLE. Patient reports lupus symptoms continue to improve: no rash, joint pain minimal, no oral ulcers. However, she continues to have fatigue and has developed a persistent dry cough over the past several weeks. Also reports intermittent low-grade fevers to 100.3F. She attributes the cough to "allergies" and the fevers to "fighting something off." Prednisone tapered to 10 mg daily per plan. Mycophenolate at 1500 mg BID.

Labs: dsDNA 1:80 (normalizing), C3 82 (near normal), C4 15 (normalized). ESR 24 (improved). CBC: WBC 4.8, hemoglobin 10.8. Creatinine 0.9, UACR 45 mg/g (continued improvement).

Assessment:
1. SLE (M32.10) - excellent serologic response. All lupus markers trending toward normal. Proteinuria resolving. Flare appears to be in remission

Plan:
- Continue prednisone taper to 7.5 mg daily
- Continue mycophenolate 1500 mg BID - maintaining steroid-sparing dose given recent flare severity
- Continue hydroxychloroquine 200 mg BID
- Regarding cough and fevers: likely viral URI or seasonal. SLE markers are improving so this does not appear to be a lupus flare component. Symptomatic treatment recommended. If persists beyond 2-3 weeks, may warrant further workup
- Follow-up labs in 6 weeks
- Follow-up in 8 weeks'
);

-- Visit 6: Pulmonology - Worsening CT, PJP vs drug-induced vs lupus pneumonitis
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 5, '2025-12-02', @new_pid, @base_enc + 5, 'twright', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up ILD with worsening symptoms. Patient reports progressive dyspnea - now short of breath at rest during episodes. Persistent dry cough worsening over past 2 months. Fevers now reaching 101F. Night sweats new. 5-pound weight loss over past 6 weeks. Currently on prednisone 10 mg (tapered from 20 mg by rheumatology), mycophenolate 1500 mg BID, hydroxychloroquine, nintedanib, TMP-SMX. Aspirin allergy.

PFTs: FVC 55% predicted (declining from 62%), DLCO 44% predicted (declining from 52%). Significant decline despite TMP-SMX and nintedanib.

CT chest: WORSENING - bilateral ground-glass opacities now diffuse and more extensive, NEW areas of consolidation in both lower lobes and right middle lobe. Previous right lower lobe consolidation has enlarged. Pattern is now more confluent and concerning. This pattern could represent: (1) PJP pneumonia - classic bilateral GGOs in immunocompromised host, (2) organizing pneumonia / drug-induced pneumonitis from mycophenolate, (3) lupus pneumonitis, or (4) ILD progression

Labs: WBC 4.8, hemoglobin 10.4. LDH 420 (significantly elevated - concerning for PJP). Beta-D-glucan 310 pg/mL (markedly elevated, >80 positive). CRP 6.8. SpO2 90% at rest on room air.

Assessment:
1. WORSENING BILATERAL PULMONARY INFILTRATES in heavily immunosuppressed patient. The differential is critical:
   - PJP pneumonia: MOST LIKELY given elevated beta-D-glucan (310), markedly elevated LDH (420), bilateral GGOs, and heavy immunosuppression. TMP-SMX prophylactic dose may be insufficient if PJP is already established
   - Mycophenolate-induced pneumonitis: possible, as mycophenolate was recently increased
   - Lupus pneumonitis: possible but SLE serologic markers are improving per rheumatology
   - ILD progression: possible but the rapid pace and pattern are more suggestive of superimposed infection
2. Cannot definitively distinguish these without bronchoscopy

Plan:
- BRONCHOSCOPY with BAL scheduled for next week for definitive diagnosis (PJP PCR, cytology, cultures, cell differential)
- Increase TMP-SMX to treatment dose (TMP 15-20 mg/kg/day in divided doses) empirically pending bronchoscopy results
- THIS IS URGENT: If PJP is confirmed, immunosuppression must be reduced. However, rheumatology continues mycophenolate at 1500 mg BID. Need to communicate with rheumatology that the worsening pulmonary status may be directly caused by the level of immunosuppression, NOT by lupus progression
- CONCERNED that rheumatology has been dismissing the respiratory symptoms as "viral" while the CT shows progressive bilateral infiltrates and the patient is on heavy immunosuppression
- Supplemental oxygen increased to 3L NC at rest, higher with exertion
- Patient counseled on severity of situation and the importance of prompt diagnosis
- Infectious disease consultation requested
- Follow-up in 1-2 weeks pending bronchoscopy results'
);

-- Visit 7: Rheumatology - Worsening symptoms, suspects SLE flare, considers increasing immunosuppression
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 6, '2026-01-20', @new_pid, @base_enc + 6, 'akim', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
47-year-old female with SLE presents with worsening symptoms over the past 2 months. Reports increasing fatigue, persistent dyspnea at rest, fevers to 101F, and progressive weight loss (8 pounds over 2 months). Night sweats present. The severity of her overall decline is notable. Currently on prednisone 7.5 mg (tapered per plan), mycophenolate 1500 mg BID, hydroxychloroquine. States she is also being seen by pulmonology for "a lung condition" but is not clear on the details.

Labs: dsDNA 1:160 (rising from 1:80 - concerning for reactivation). C3 65 (declining from 82). C4 10 (declining). ESR 48 (rising). CBC: WBC 3.8 (leukopenic), hemoglobin 10.2 (declining). Creatinine 1.0, UACR 75 mg/g (rising from 45).

Assessment:
1. SLE (M32.10) - POSSIBLE FLARE REACTIVATION. The rising dsDNA, declining complements, worsening proteinuria, and constitutional symptoms (fevers, weight loss, fatigue) are consistent with a lupus flare. This may indicate that the prednisone taper was too aggressive or that mycophenolate at current dose is insufficient

Plan:
- The clinical picture suggests lupus reactivation despite ongoing immunosuppression
- INCREASE prednisone back to 20 mg daily to address potential flare
- Consider increasing mycophenolate to 3000 mg/day (1500 mg BID) if no improvement in 2 weeks, OR switching to cyclophosphamide if this represents a severe flare with renal involvement
- Recheck UACR in 2 weeks - if rising significantly, renal biopsy will be necessary
- Continue hydroxychloroquine 200 mg BID
- Patient mentions seeing pulmonology - the dyspnea could be lupus-related pleuritis or pneumonitis rather than a separate lung condition. Will consider this in differential
- Follow-up in 3 weeks for reassessment
- STAT CBC with differential, CMP, complement levels, urinalysis'
);

-- Visit 8: Pulmonology - PJP confirmed, patient critically ill, urgent coordination needed
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 7, '2026-02-24', @new_pid, @base_enc + 7, 'twright', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
URGENT. Follow-up with bronchoscopy results and critically worsening clinical status. Patient is now requiring 5L supplemental oxygen at rest, SpO2 88% on room air. Has lost 12 pounds total over 4 months. Persistent high fevers to 102F. Productive cough now with scant whitish sputum. Appears cachectic and fatigued. CRITICALLY, patient reports that rheumatology INCREASED her prednisone from 7.5 mg back to 20 mg daily approximately 4 weeks ago and is considering further immunosuppression escalation for a suspected lupus flare.

Bronchoscopy BAL results (performed 2 weeks ago):
- PJP PCR: POSITIVE (Pneumocystis jirovecii detected)
- BAL cytology: foamy exudates consistent with PJP
- BAL cell differential: lymphocyte-predominant (68%)
- Bacterial and fungal cultures: negative
- AFB smear and culture: negative

PFTs: FVC 45% predicted (critical decline from 55%), DLCO 36% predicted.
CT chest (current): Diffuse bilateral ground-glass opacities with areas of consolidation. Near-complete bilateral involvement. Consistent with severe PJP pneumonia.

Labs: LDH 580 (markedly elevated). Beta-D-glucan 480 (markedly elevated). WBC 3.2, hemoglobin 9.8. A-a gradient 45 mmHg (severely elevated). CRP 12.4.

Assessment:
1. CONFIRMED PJP PNEUMONIA - Pneumocystis jirovecii pneumonia confirmed on BAL PCR and cytology. This is a DIRECT CONSEQUENCE of heavy immunosuppression (prednisone + mycophenolate for SLE) causing opportunistic infection
2. CRITICAL CROSS-SPECIALTY COORDINATION FAILURE:
   - Rheumatology recently INCREASED immunosuppression (prednisone from 7.5 to 20 mg) interpreting the worsening symptoms as an SLE flare. This is the OPPOSITE of what this patient needs
   - The rising dsDNA and declining complements that rheumatology interpreted as lupus reactivation may actually reflect the systemic inflammatory response to PJP infection, which can mimic SLE flare serologically
   - Increasing immunosuppression in the setting of active PJP is extremely dangerous and will worsen the infection
3. Patient is critically ill with severe PJP and declining respiratory function

Plan:
- HIGH-DOSE TMP-SMX treatment: TMP 15 mg/kg/day IV divided q6h x 21 days. Patient needs admission for IV therapy
- MUST add adjunctive corticosteroids for PJP: prednisone 40 mg BID x 5 days, then 40 mg daily x 5 days, then 20 mg daily x 11 days (paradoxically, high-dose steroids are standard of care for moderate-severe PJP to reduce inflammatory lung injury, but this must be the PJP steroid protocol NOT empiric lupus flare dosing)
- URGENT REQUEST TO RHEUMATOLOGY: HOLD mycophenolate immediately. The immunosuppression is driving the PJP and must be reduced. The current clinical picture is NOT a lupus flare - it is an opportunistic infection caused by immunosuppression
- Mycophenolate should remain held until PJP is fully treated and patient is clinically stable, then a careful reassessment of immunosuppression level should be conducted jointly between rheumatology and pulmonology
- Hydroxychloroquine can continue (minimal immunosuppressive effect)
- Admission to hospital for IV antibiotics, respiratory support, and close monitoring
- If respiratory status worsens (SpO2 <85% on 6L NC, PaO2 <60), ICU transfer for possible non-invasive ventilation or intubation
- FORMAL REQUEST for joint rheumatology-pulmonology conference to establish coordinated treatment plan going forward. The lack of communication between specialties has contributed to a life-threatening situation'
);

-- Clinical notes form links
INSERT INTO forms (date, encounter, form_name, form_id, pid, formdir, authorized, user, groupname, provider_id) VALUES
  ('2025-04-03 09:00:00', @base_enc + 0, 'Clinical Notes', @base_form_id + 0, @new_pid, 'clinical_notes', 1, 'akim',    'Default', @rheum_id),
  ('2025-05-15 10:30:00', @base_enc + 1, 'Clinical Notes', @base_form_id + 1, @new_pid, 'clinical_notes', 1, 'twright', 'Default', @pulm_id),
  ('2025-07-01 14:00:00', @base_enc + 2, 'Clinical Notes', @base_form_id + 2, @new_pid, 'clinical_notes', 1, 'akim',    'Default', @rheum_id),
  ('2025-08-26 09:30:00', @base_enc + 3, 'Clinical Notes', @base_form_id + 3, @new_pid, 'clinical_notes', 1, 'twright', 'Default', @pulm_id),
  ('2025-10-14 11:00:00', @base_enc + 4, 'Clinical Notes', @base_form_id + 4, @new_pid, 'clinical_notes', 1, 'akim',    'Default', @rheum_id),
  ('2025-12-02 10:00:00', @base_enc + 5, 'Clinical Notes', @base_form_id + 5, @new_pid, 'clinical_notes', 1, 'twright', 'Default', @pulm_id),
  ('2026-01-20 13:30:00', @base_enc + 6, 'Clinical Notes', @base_form_id + 6, @new_pid, 'clinical_notes', 1, 'akim',    'Default', @rheum_id),
  ('2026-02-24 09:00:00', @base_enc + 7, 'Clinical Notes', @base_form_id + 7, @new_pid, 'clinical_notes', 1, 'twright', 'Default', @pulm_id);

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

SELECT '--- Verification: Sofia Test Acosta (SLE + ILD) ---' AS '';

SELECT 'Providers' AS entity, COUNT(*) AS count
FROM users WHERE username IN ('akim', 'twright');

SELECT 'Patient' AS entity, COUNT(*) AS count
FROM patient_data WHERE fname = 'Sofia' AND lname = 'Acosta' AND mname = 'Test';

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
