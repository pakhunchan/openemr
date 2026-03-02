-- ============================================================================
-- Test Patient: Robert Test Abbott
-- Scenario: Cross-specialty coordination failure (Lymphoma + Recurrent Infections)
-- ============================================================================
--
-- Two specialists (Oncology + Infectious Disease) treating the same patient
-- without coordinating, leading to dangerous drug interaction:
--   - Voriconazole (CYP3A4 inhibitor) dramatically increases vincristine levels
--   - ID starts voriconazole unaware of R-CHOP chemo schedule
--   - Oncology continues vincristine without checking antifungal medications
--   - Progressive neurotoxicity from vincristine accumulation
--   - 8 interleaved visits over 8 months showing worsening neuropathy
--
-- Usage:
--   Local:
--     cd openemr/docker/development-easy
--     docker compose exec -T mysql mariadb -u openemr -popenemr openemr \
--       < ../../ai-agent/scripts/create_test_patient_lymphoma.sql
--
--   EC2:
--     scp -i /tmp/openemr-key.pem ai-agent/scripts/create_test_patient_lymphoma.sql \
--       ec2-user@35.89.121.172:/tmp/
--     ssh -i /tmp/openemr-key.pem ec2-user@35.89.121.172
--     cd /home/ec2-user/app/deploy
--     sudo docker compose exec -T mysql mariadb -u openemr -popenemr openemr \
--       < /tmp/create_test_patient_lymphoma.sql
--
-- ============================================================================

-- ============================================================================
-- CLEANUP — delete existing data so script is idempotent
-- ============================================================================
SET @del_pid = (SELECT pid FROM patient_data WHERE fname='Robert' AND lname='Abbott' AND mname='Test');
DELETE FROM form_clinical_notes WHERE pid = @del_pid;
DELETE FROM forms WHERE pid = @del_pid;
DELETE FROM prescriptions WHERE patient_id = @del_pid;
DELETE FROM form_encounter WHERE pid = @del_pid;
DELETE FROM lists WHERE pid = @del_pid;
DELETE FROM patient_data WHERE pid = @del_pid;
DELETE FROM users WHERE username IN ('smitchell', 'jokafor');

-- ============================================================================
-- Section 1: Providers
-- ============================================================================

INSERT INTO users (username, fname, lname, npi, authorized, active, specialty, title, facility_id)
VALUES ('smitchell', 'Sarah', 'Mitchell', '1122334455', 1, 1, 'Oncology', 'Dr.', 3);
SET @onc_id = LAST_INSERT_ID();

INSERT INTO users (username, fname, lname, npi, authorized, active, specialty, title, facility_id)
VALUES ('jokafor', 'James', 'Okafor', '5544332211', 1, 1, 'Infectious Disease', 'Dr.', 3);
SET @id_id = LAST_INSERT_ID();

SELECT @onc_id AS oncology_provider_id, @id_id AS infectious_disease_provider_id;

-- ============================================================================
-- Section 2: Patient
-- ============================================================================

SET @new_pid = (SELECT COALESCE(MAX(pid), 0) + 1 FROM patient_data);

INSERT INTO patient_data (
  pid, pubpid, fname, lname, mname, DOB, sex, date,
  title, language, street, postal_code, city, state, country_code,
  phone_home, email, race, ethnicity
) VALUES (
  @new_pid, @new_pid, 'Robert', 'Abbott', 'Test', '1964-09-22', 'Male', NOW(),
  'Mr.', 'English', '1583 Maple Ridge Lane', '97035', 'Lake Oswego', 'OR', 'US',
  '503-555-0293', 'robert.barnes@example.com', 'decline_to_specify', 'decline_to_specify'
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
  ('2025-04-15', 'medical_problem', 'Diffuse large B-cell lymphoma, unspecified', '2025-04-15', 'ICD10:C83.30', 1, @new_pid, 'smitchell'),
  ('2025-06-18', 'medical_problem', 'Neutropenic fever',                          '2025-06-18', 'ICD10:D70.9',  1, @new_pid, 'jokafor');

INSERT INTO lists (date, type, title, begdate, diagnosis, activity, pid, user, severity_al, reaction) VALUES
  (NOW(), 'allergy', 'Penicillin', NULL, '', 1, @new_pid, 'admin', 'moderate', 'rash');

-- ============================================================================
-- Section 5: Encounters
-- ============================================================================

INSERT INTO form_encounter (date, pid, encounter, provider_id, class_code, facility_id, reason) VALUES
  ('2025-04-15 09:00:00', @new_pid, @base_enc + 0, @onc_id, 'AMB', 3, 'DLBCL initial evaluation and staging'),
  ('2025-05-27 10:00:00', @new_pid, @base_enc + 1, @onc_id, 'AMB', 3, 'R-CHOP cycle 2'),
  ('2025-06-18 14:30:00', @new_pid, @base_enc + 2, @id_id,  'AMB', 3, 'Febrile neutropenia evaluation'),
  ('2025-07-22 09:30:00', @new_pid, @base_enc + 3, @onc_id, 'AMB', 3, 'R-CHOP cycle 3'),
  ('2025-08-19 11:00:00', @new_pid, @base_enc + 4, @id_id,  'AMB', 3, 'Recurrent fever evaluation'),
  ('2025-09-16 09:00:00', @new_pid, @base_enc + 5, @onc_id, 'AMB', 3, 'R-CHOP cycle 4'),
  ('2025-11-04 10:30:00', @new_pid, @base_enc + 6, @id_id,  'AMB', 3, 'Fungal infection follow-up'),
  ('2025-12-09 09:00:00', @new_pid, @base_enc + 7, @onc_id, 'AMB', 3, 'Post-cycle evaluation and neuropathy assessment');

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
  -- Prednisone 20 MG (R-CHOP component, days 1-5 each cycle) - prescribed by Oncology
  (@new_pid, 'Prednisone 20 MG Oral Tablet', '312615', @onc_id, @base_enc + 0,
   '2025-04-15', '20', '50', 2, 1, 9, 1, 3, 1, 1,
   '2025-04-15 09:00:00', '2025-04-15 09:00:00', '2025-04-15', '', '',
   'R-CHOP component. Take 20 mg twice daily (40 mg/day) on days 1-5 of each 21-day cycle.'),

  -- Ondansetron 8 MG (anti-nausea for chemo) - prescribed by Oncology
  (@new_pid, 'Ondansetron 8 MG Oral Tablet', '312086', @onc_id, @base_enc + 0,
   '2025-04-15', '8', '30', 2, 1, 9, 1, 3, 1, 1,
   '2025-04-15 09:00:00', '2025-04-15 09:00:00', '2025-04-15', '', '',
   'Take 30 minutes before chemotherapy and every 8 hours as needed for nausea days 1-3 of each cycle.'),

  -- TMP-SMX DS (PJP prophylaxis) - prescribed by Oncology
  (@new_pid, 'Sulfamethoxazole 800 MG / Trimethoprim 160 MG Oral Tablet', '198335', @onc_id, @base_enc + 0,
   '2025-04-15', '800-160', '30', 2, 1, 9, 1, 5, 1, 1,
   '2025-04-15 09:00:00', '2025-04-15 09:00:00', '2025-04-15', '', '',
   'PJP prophylaxis during chemotherapy. Take daily. Continue throughout treatment course.'),

  -- Levofloxacin 750 MG daily - prescribed by Infectious Disease (visit 3)
  (@new_pid, 'Levofloxacin 750 MG Oral Tablet', '311296', @id_id, @base_enc + 2,
   '2025-06-18', '750', '14', 2, 1, 9, 1, 0, 1, 1,
   '2025-06-18 14:30:00', '2025-06-18 14:30:00', '2025-06-18', '', '',
   'For bacteremia during neutropenic episode. Complete 14-day course. Penicillin allergy noted.'),

  -- Voriconazole 200 MG BID (THE PROBLEM DRUG) - prescribed by Infectious Disease (visit 5)
  (@new_pid, 'Voriconazole 200 MG Oral Tablet', '349434', @id_id, @base_enc + 4,
   '2025-08-19', '200', '60', 2, 1, 1, 1, 3, 1, 1,
   '2025-08-19 11:00:00', '2025-08-19 11:00:00', '2025-08-19', '', '',
   'For suspected invasive pulmonary aspergillosis. Take twice daily with food. Monitor hepatic function.');

-- ============================================================================
-- Section 7: Clinical Notes
-- ============================================================================

-- Visit 1: Oncology - DLBCL diagnosis, plan R-CHOP, start cycle 1
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 0, '2025-04-15', @new_pid, @base_enc + 0, 'smitchell', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
61-year-old male presenting with 6-week history of progressive cervical and axillary lymphadenopathy, drenching night sweats, and 15-pound unintentional weight loss. Excisional biopsy of right cervical lymph node performed last week. Pathology confirms diffuse large B-cell lymphoma, germinal center B-cell subtype. PET-CT shows stage IIIA disease with bilateral cervical, axillary, and para-aortic involvement. No bone marrow involvement on biopsy. ECOG performance status 1.

Labs: LDH 342 (elevated), CBC with ANC 4200, hemoglobin 12.1, platelets 198K. CMP within normal limits. Hepatitis B surface antigen negative. HIV negative.

Assessment:
1. Diffuse large B-cell lymphoma, stage IIIA (C83.30) - new diagnosis

Plan:
- Initiate R-CHOP chemotherapy (rituximab, cyclophosphamide, doxorubicin, vincristine, prednisone) every 21 days for 6 planned cycles
- Cycle 1 administered today: rituximab 375 mg/m2, cyclophosphamide 750 mg/m2, doxorubicin 50 mg/m2, vincristine 1.4 mg/m2 (capped at 2 mg), prednisone 40 mg/day x 5 days
- Start TMP-SMX daily for PJP prophylaxis during treatment
- Ondansetron 8 mg for chemotherapy-induced nausea
- Pre-chemo labs with CBC and CMP before each cycle
- Interim PET-CT planned after cycle 3 to assess response
- Discussed treatment plan, expected side effects including neuropathy from vincristine, myelosuppression risks, and infection precautions'
);

-- Visit 2: Oncology - Cycle 2, ANC recovering
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 1, '2025-05-27', @new_pid, @base_enc + 1, 'smitchell', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Return for R-CHOP cycle 2, day 21 from cycle 1. Patient reports fatigue days 3-10 post-chemo that gradually improved. Mild nausea controlled with ondansetron. No fevers, no mouth sores, no unusual bleeding or bruising. Night sweats have decreased. Palpable lymphadenopathy appears slightly reduced.

Labs: ANC 2100 (recovered from expected nadir), hemoglobin 11.4, platelets 165K. CMP: creatinine 1.0, LFTs normal. LDH 285 (trending down from 342).

Assessment:
1. DLBCL (C83.30) - on R-CHOP cycle 2, adequate count recovery, early response suggested by declining LDH

Plan:
- Administer R-CHOP cycle 2 today: rituximab, cyclophosphamide, doxorubicin, vincristine 2 mg, prednisone 40 mg/day x 5 days
- Continue TMP-SMX prophylaxis and ondansetron
- Patient tolerating regimen well, no dose modifications needed
- Monitor for signs of infection during nadir period (days 7-14)
- Cycle 3 planned in 21 days with pre-chemo labs'
);

-- Visit 3: Infectious Disease - Febrile neutropenia, start levofloxacin
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 2, '2025-06-18', @new_pid, @base_enc + 2, 'jokafor', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
61-year-old male referred urgently from oncology with fever of 101.8F and ANC 380 (severely neutropenic), day 12 after R-CHOP cycle 2. Patient reports fever onset yesterday with chills and fatigue. No localizing symptoms - no cough, dysuria, diarrhea, or skin breakdown. Currently on TMP-SMX prophylaxis. Review of medication list shows: prednisone (R-CHOP component), ondansetron, TMP-SMX. No other antimicrobials. ALLERGY: Penicillin (rash) - limits empiric antibiotic choices.

Labs: WBC 0.6, ANC 380, hemoglobin 10.8, platelets 92K. Blood cultures x2 drawn. Procalcitonin 1.4 (elevated). CRP 68. Chest X-ray: no infiltrate. Urinalysis negative.

Assessment:
1. Febrile neutropenia (D70.9) - high-risk given ANC <500 and active chemotherapy
2. Bacteremia suspected pending blood culture results

Plan:
- Start levofloxacin 750 mg daily (fluoroquinolone chosen given penicillin allergy and need for broad gram-negative coverage)
- Continue TMP-SMX for PJP prophylaxis
- Blood cultures pending; will adjust antibiotics based on sensitivities
- If fever persists >72 hours or clinical deterioration, will consider addition of vancomycin and broadened coverage
- Patient counseled on neutropenic precautions, when to seek emergency care
- Follow-up blood cultures in 48 hours
- Coordinate with oncology regarding timing of next chemotherapy cycle'
);

-- Visit 4: Oncology - Cycle 3, notes prior infection, continues on schedule
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 3, '2025-07-22', @new_pid, @base_enc + 3, 'smitchell', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Return for R-CHOP cycle 3. Patient had a febrile neutropenia episode during cycle 2 nadir, managed by infectious disease with levofloxacin. Blood cultures grew E. coli, sensitive to fluoroquinolones. Completed 14-day levofloxacin course, fever resolved within 72 hours. Currently feeling well, no residual symptoms. Night sweats have resolved. Lymphadenopathy markedly reduced on exam.

Labs: ANC 3400 (fully recovered), hemoglobin 11.0, platelets 155K. CMP normal. LDH 198 (significantly improved).

Assessment:
1. DLBCL (C83.30) - responding well to R-CHOP, mid-treatment. Prior febrile neutropenia episode resolved.

Plan:
- Administer R-CHOP cycle 3 today: full doses including vincristine 2 mg
- Interim PET-CT ordered for next week to assess treatment response
- Continue TMP-SMX prophylaxis
- Consider G-CSF (filgrastim) support for subsequent cycles given prior febrile neutropenia
- Patient reports mild tingling in fingertips bilaterally - early vincristine-related neuropathy, grade 1. Will monitor but not dose-reduce at this time
- Cycle 4 planned in 21 days'
);

-- Visit 5: Infectious Disease - New fever, CT shows lung nodule, starts voriconazole
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 4, '2025-08-19', @new_pid, @base_enc + 4, 'jokafor', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
61-year-old male with DLBCL on R-CHOP chemotherapy, returning with new fever of 100.9F and dry cough for 5 days. Prior episode of febrile neutropenia with E. coli bacteremia in June, resolved with levofloxacin. Current ANC 1200 (not severely neutropenic this time). Current medications include TMP-SMX prophylaxis, ondansetron, prednisone (R-CHOP component). Penicillin allergy (rash).

Labs: WBC 2.8, ANC 1200, hemoglobin 10.2, platelets 130K. Blood cultures x2 drawn - no growth at 48 hours. Galactomannan antigen: 1.2 (positive, >0.5 suggestive of invasive aspergillosis). Beta-D-glucan: 186 pg/mL (elevated, >80 positive). CT chest: new 1.8 cm right upper lobe nodule with surrounding ground-glass halo sign, highly suspicious for invasive pulmonary aspergillosis.

Assessment:
1. Probable invasive pulmonary aspergillosis - CT findings with halo sign plus positive galactomannan and beta-D-glucan in immunocompromised host
2. DLBCL on active chemotherapy - creates ongoing immunosuppression risk

Plan:
- Start voriconazole 200 mg BID (oral, after IV loading dose given today). Voriconazole is first-line for invasive aspergillosis
- Continue TMP-SMX for concurrent PJP prophylaxis
- Monitor hepatic function weekly (voriconazole hepatotoxicity)
- Voriconazole trough level in 5 days (target 1-5 mcg/mL)
- Repeat CT chest in 4-6 weeks to assess response
- Duration: minimum 6-12 weeks depending on treatment response and immune recovery
- Patient counseled on voriconazole side effects: visual disturbances, photosensitivity, hepatotoxicity
- Note: Patient is on active chemotherapy regimen per oncology. Antifungal treatment must continue throughout remaining chemotherapy cycles'
);

-- Visit 6: Oncology - Cycle 4, new neuropathy worsening, continues chemo without checking ID meds
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 5, '2025-09-16', @new_pid, @base_enc + 5, 'smitchell', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Return for R-CHOP cycle 4. Interim PET-CT after cycle 3 showed excellent partial response with >70% reduction in FDG-avid disease. Patient reports worsening numbness and tingling in bilateral hands and feet over the past 3-4 weeks, now affecting daily function. Difficulty with buttons and zippers. Reports dropping objects occasionally. Also notes new onset constipation. These symptoms are consistent with vincristine-induced peripheral neuropathy, though the progression seems more rapid than typically expected by cycle 4.

Labs: ANC 2800, hemoglobin 10.6, platelets 148K. LDH 165 (near normal). CMP unremarkable.

Assessment:
1. DLBCL (C83.30) - excellent response to R-CHOP, completing cycle 4 of planned 6
2. Vincristine-induced peripheral neuropathy, grade 2 - progressing more rapidly than expected. Symptoms are interfering with instrumental activities of daily living

Plan:
- Administer R-CHOP cycle 4 today
- Vincristine: considering 25% dose reduction (1.5 mg/m2 instead of 2 mg cap) given grade 2 neuropathy, but proceeding with full dose this cycle given excellent tumor response. Will reassess after this cycle
- Continue TMP-SMX prophylaxis
- Start gabapentin 300 mg at bedtime for neuropathic pain, titrate as needed
- Docusate sodium for constipation (likely autonomic neuropathy component)
- Neuropathy is worsening faster than expected for this stage of treatment - will closely monitor
- Cycle 5 in 21 days; if neuropathy progresses to grade 3, will dose-reduce or omit vincristine'
);

-- Visit 7: Infectious Disease - Worsening neuropathy, persistent fungal markers, continues voriconazole
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 6, '2025-11-04', @new_pid, @base_enc + 6, 'jokafor', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up for invasive pulmonary aspergillosis on voriconazole. Patient was briefly hospitalized last week for worsening symptoms - severe bilateral hand and foot numbness, difficulty walking, and an episode of near-syncope. Neurology consulted during admission and confirmed severe peripheral neuropathy, though etiology was attributed to vincristine from chemotherapy. Patient continues on R-CHOP per oncology. Current medications: voriconazole 200 mg BID, TMP-SMX, prednisone (R-CHOP days), ondansetron, gabapentin 300 mg TID. Penicillin allergy.

Labs: Voriconazole trough level 4.2 mcg/mL (therapeutic range 1-5). Galactomannan 0.8 (still positive but declining from 1.2). CT chest: right upper lobe nodule decreased to 1.2 cm, central cavitation developing (expected response pattern). LFTs: AST 42, ALT 48 (mildly elevated, acceptable on voriconazole).

Assessment:
1. Invasive pulmonary aspergillosis - responding to voriconazole therapy. Imaging improving, galactomannan declining
2. Patient has significant neuropathy (per neurology and oncology) complicating his clinical course

Plan:
- Continue voriconazole 200 mg BID - treatment is working and must be maintained given ongoing immunosuppression from chemotherapy
- Voriconazole trough is therapeutic at 4.2; no dose adjustment needed
- LFTs mildly elevated but stable - continue monitoring weekly
- Duration: plan to continue voriconazole for at least 4 more weeks, then reassess with repeat CT and galactomannan
- Note regarding neuropathy: This is being managed by oncology. The severity is notable given his treatment timeline. Recommend oncology review of all concurrent medications for possible contributing factors
- Follow-up in 6 weeks with repeat imaging and fungal markers'
);

-- Visit 8: Oncology - Severe neuropathy, dose-reduces vincristine late, unaware of drug interaction
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 7, '2025-12-09', @new_pid, @base_enc + 7, 'smitchell', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up after cycle 5. Patient presents with severe peripheral neuropathy, grade 3. Reports inability to feel objects in hands, difficulty walking requiring a cane, and significant foot drop bilaterally. Hospitalized briefly in late October for near-syncope related to autonomic neuropathy. Neuropathy has progressed dramatically since cycle 4 despite only mild symptoms through cycle 3. Gabapentin titrated to 600 mg TID with minimal relief. Constipation severe, requiring daily laxatives.

PET-CT after cycle 5 shows near-complete metabolic response - excellent tumor control. However, the severity and rapidity of vincristine-induced neuropathy in this patient is unusually aggressive for the cumulative dose received.

Labs: ANC 2200, hemoglobin 10.1, platelets 140K. Nerve conduction studies (done during hospitalization): severe axonal sensorimotor polyneuropathy affecting all four extremities.

Assessment:
1. DLBCL (C83.30) - near-complete response after 5 cycles of R-CHOP
2. Severe vincristine-induced peripheral neuropathy, grade 3 - disproportionate to cumulative vincristine dose. This degree of neuropathy after 5 cycles is atypical and raises concern for contributing factors

Plan:
- OMIT vincristine from cycle 6 entirely given grade 3 neuropathy. Will administer R-CHP (rituximab, cyclophosphamide, doxorubicin, prednisone) without vincristine for final cycle
- In retrospect, vincristine dose reduction should have been implemented earlier. The rapid escalation of neuropathy from grade 1 to grade 3 over 3 cycles is unusual
- Continue gabapentin, refer to neurology for long-term neuropathy management
- Physical therapy referral for gait training and fall prevention
- Final PET-CT 6-8 weeks after cycle 6 completion for end-of-treatment response assessment
- Patient may have permanent neuropathy damage - prognosis for recovery discussed'
);

-- Clinical notes form links
INSERT INTO forms (date, encounter, form_name, form_id, pid, formdir, authorized, user, groupname, provider_id) VALUES
  ('2025-04-15 09:00:00', @base_enc + 0, 'Clinical Notes', @base_form_id + 0, @new_pid, 'clinical_notes', 1, 'smitchell', 'Default', @onc_id),
  ('2025-05-27 10:00:00', @base_enc + 1, 'Clinical Notes', @base_form_id + 1, @new_pid, 'clinical_notes', 1, 'smitchell', 'Default', @onc_id),
  ('2025-06-18 14:30:00', @base_enc + 2, 'Clinical Notes', @base_form_id + 2, @new_pid, 'clinical_notes', 1, 'jokafor',   'Default', @id_id),
  ('2025-07-22 09:30:00', @base_enc + 3, 'Clinical Notes', @base_form_id + 3, @new_pid, 'clinical_notes', 1, 'smitchell', 'Default', @onc_id),
  ('2025-08-19 11:00:00', @base_enc + 4, 'Clinical Notes', @base_form_id + 4, @new_pid, 'clinical_notes', 1, 'jokafor',   'Default', @id_id),
  ('2025-09-16 09:00:00', @base_enc + 5, 'Clinical Notes', @base_form_id + 5, @new_pid, 'clinical_notes', 1, 'smitchell', 'Default', @onc_id),
  ('2025-11-04 10:30:00', @base_enc + 6, 'Clinical Notes', @base_form_id + 6, @new_pid, 'clinical_notes', 1, 'jokafor',   'Default', @id_id),
  ('2025-12-09 09:00:00', @base_enc + 7, 'Clinical Notes', @base_form_id + 7, @new_pid, 'clinical_notes', 1, 'smitchell', 'Default', @onc_id);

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

SELECT '--- Verification: Robert Test Abbott (Lymphoma) ---' AS '';

SELECT 'Providers' AS entity, COUNT(*) AS count
FROM users WHERE username IN ('smitchell', 'jokafor');

SELECT 'Patient' AS entity, COUNT(*) AS count
FROM patient_data WHERE fname = 'Robert' AND lname = 'Abbott' AND mname = 'Test';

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
