-- ============================================================================
-- Test Patient: James Test Archer
-- Scenario: Cross-specialty coordination failure (Atrial Fibrillation + Major Depression)
-- ============================================================================
--
-- Two specialists (Cardiology + Psychiatry) treating the same patient without
-- coordinating, leading to dangerous medication interactions:
--   - Furosemide causes volume depletion → lithium accumulates → toxicity
--   - SSRI (sertraline) + anticoagulant (apixaban) → increased bleeding risk
--   - Neither specialist reviews the other's medication list
--   - 8 interleaved visits over 10 months showing progressive lithium toxicity
--
-- Usage:
--   Local:
--     cd openemr/docker/development-easy
--     docker compose exec -T mysql mariadb -u openemr -popenemr openemr \
--       < ../../ai-agent/scripts/create_test_patient_afib.sql
--
--   EC2:
--     scp -i /tmp/openemr-key.pem ai-agent/scripts/create_test_patient_afib.sql \
--       ec2-user@35.89.121.172:/tmp/
--     ssh -i /tmp/openemr-key.pem ec2-user@35.89.121.172
--     cd /home/ec2-user/app/deploy
--     sudo docker compose exec -T mysql mariadb -u openemr -popenemr openemr \
--       < /tmp/create_test_patient_afib.sql
--
-- ============================================================================

-- ============================================================================
-- CLEANUP — delete existing data so script is idempotent
-- ============================================================================
SET @del_pid = (SELECT pid FROM patient_data WHERE fname='James' AND lname='Archer' AND mname='Test');
DELETE FROM form_clinical_notes WHERE pid = @del_pid;
DELETE FROM forms WHERE pid = @del_pid;
DELETE FROM prescriptions WHERE patient_id = @del_pid;
DELETE FROM form_encounter WHERE pid = @del_pid;
DELETE FROM lists WHERE pid = @del_pid;
DELETE FROM patient_data WHERE pid = @del_pid;
DELETE FROM users WHERE username IN ('phuang', 'mtorres');

-- ============================================================================
-- Section 1: Providers
-- ============================================================================

INSERT INTO users (username, fname, lname, npi, authorized, active, specialty, title, facility_id)
VALUES ('phuang', 'Patricia', 'Huang', '2233445566', 1, 1, 'Cardiology', 'Dr.', 3);
SET @cardio_id = LAST_INSERT_ID();

INSERT INTO users (username, fname, lname, npi, authorized, active, specialty, title, facility_id)
VALUES ('mtorres', 'Michael', 'Torres', '6655443322', 1, 1, 'Psychiatry', 'Dr.', 3);
SET @psych_id = LAST_INSERT_ID();

SELECT @cardio_id AS cardiology_provider_id, @psych_id AS psychiatry_provider_id;

-- ============================================================================
-- Section 2: Patient
-- ============================================================================

SET @new_pid = (SELECT COALESCE(MAX(pid), 0) + 1 FROM patient_data);

INSERT INTO patient_data (
  pid, pubpid, fname, lname, mname, DOB, sex, date,
  title, language, street, postal_code, city, state, country_code,
  phone_home, email, race, ethnicity
) VALUES (
  @new_pid, @new_pid, 'James', 'Archer', 'Test', '1957-11-03', 'Male', NOW(),
  'Mr.', 'English', '4210 Fernwood Court', '97213', 'Portland', 'OR', 'US',
  '503-555-0418', 'james.crawford@example.com', 'decline_to_specify', 'decline_to_specify'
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
  ('2025-04-01', 'medical_problem', 'Atrial fibrillation, unspecified',              '2025-04-01', 'ICD10:I48.91', 1, @new_pid, 'phuang'),
  ('2025-05-13', 'medical_problem', 'Major depressive disorder, recurrent, moderate', '2025-05-13', 'ICD10:F33.1',  1, @new_pid, 'mtorres');

INSERT INTO lists (date, type, title, begdate, diagnosis, activity, pid, user, severity_al, reaction) VALUES
  (NOW(), 'allergy', 'Codeine', NULL, '', 1, @new_pid, 'admin', 'mild', 'nausea');

-- ============================================================================
-- Section 5: Encounters
-- ============================================================================

INSERT INTO form_encounter (date, pid, encounter, provider_id, class_code, facility_id, reason) VALUES
  ('2025-04-01 09:00:00', @new_pid, @base_enc + 0, @cardio_id, 'AMB', 3, 'AFib initial evaluation'),
  ('2025-05-13 14:00:00', @new_pid, @base_enc + 1, @psych_id,  'AMB', 3, 'Depression evaluation'),
  ('2025-07-08 10:30:00', @new_pid, @base_enc + 2, @cardio_id, 'AMB', 3, 'AFib follow-up'),
  ('2025-08-12 13:00:00', @new_pid, @base_enc + 3, @psych_id,  'AMB', 3, 'Depression follow-up'),
  ('2025-10-07 09:30:00', @new_pid, @base_enc + 4, @cardio_id, 'AMB', 3, 'AFib follow-up'),
  ('2025-11-18 14:30:00', @new_pid, @base_enc + 5, @psych_id,  'AMB', 3, 'Psychiatry follow-up'),
  ('2026-01-06 10:00:00', @new_pid, @base_enc + 6, @cardio_id, 'AMB', 3, 'AFib follow-up and edema management'),
  ('2026-02-11 09:00:00', @new_pid, @base_enc + 7, @psych_id,  'AMB', 3, 'Urgent psychiatry evaluation');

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
  -- Apixaban 5 MG BID - prescribed by Cardiology (visit 1)
  (@new_pid, 'Apixaban 5 MG Oral Tablet', '1364445', @cardio_id, @base_enc + 0,
   '2025-04-01', '5', '60', 2, 1, 1, 1, 5, 1, 1,
   '2025-04-01 09:00:00', '2025-04-01 09:00:00', '2025-04-01', '', '',
   'Anticoagulation for stroke prevention in atrial fibrillation. CHA2DS2-VASc score 3. Take twice daily with food.'),

  -- Metoprolol succinate 50 MG BID - prescribed by Cardiology (visit 1)
  (@new_pid, 'Metoprolol Succinate 50 MG Extended Release Oral Tablet', '866436', @cardio_id, @base_enc + 0,
   '2025-04-01', '50', '60', 2, 1, 1, 1, 5, 1, 1,
   '2025-04-01 09:00:00', '2025-04-01 09:00:00', '2025-04-01', '', '',
   'Rate control for atrial fibrillation. Target resting heart rate below 100 bpm.'),

  -- Furosemide 20 MG daily - prescribed by Cardiology (visit 3)
  (@new_pid, 'Furosemide 20 MG Oral Tablet', '310429', @cardio_id, @base_enc + 2,
   '2025-07-08', '20', '30', 2, 1, 9, 1, 5, 1, 1,
   '2025-07-08 10:30:00', '2025-07-08 10:30:00', '2025-07-08', '', '',
   'For mild fluid retention and lower extremity edema. Monitor potassium and renal function.'),

  -- Sertraline 100 MG daily - prescribed by Psychiatry (visit 2, titrated to 100 mg)
  (@new_pid, 'Sertraline 100 MG Oral Tablet', '312938', @psych_id, @base_enc + 1,
   '2025-05-13', '100', '30', 2, 1, 9, 1, 5, 1, 1,
   '2025-05-13 14:00:00', '2025-05-13 14:00:00', '2025-05-13', '', '',
   'For major depressive disorder. Started at 50 mg, titrated to 100 mg over 4 weeks. Take in the morning.'),

  -- Lithium carbonate 300 MG BID (THE PROBLEM DRUG) - prescribed by Psychiatry (visit 4)
  (@new_pid, 'Lithium Carbonate 300 MG Oral Capsule', '197889', @psych_id, @base_enc + 3,
   '2025-08-12', '300', '60', 2, 1, 1, 1, 3, 1, 1,
   '2025-08-12 13:00:00', '2025-08-12 13:00:00', '2025-08-12', '', '',
   'Augmentation for treatment-resistant depression. Baseline lithium level, renal function, and thyroid function obtained. Target therapeutic level 0.6-1.0 mEq/L. Monitor levels every 1-2 weeks initially.'),

  -- Furosemide 40 MG daily - DOSE INCREASE by Cardiology (visit 7)
  (@new_pid, 'Furosemide 40 MG Oral Tablet', '313988', @cardio_id, @base_enc + 6,
   '2026-01-06', '40', '30', 2, 1, 9, 1, 5, 1, 1,
   '2026-01-06 10:00:00', '2026-01-06 10:00:00', '2026-01-06', '', '',
   'Increased from 20 mg for worsening lower extremity edema. Replacing previous 20 mg prescription.');

-- ============================================================================
-- Section 7: Clinical Notes
-- ============================================================================

-- Visit 1: Cardiology - AFib diagnosis, start apixaban + metoprolol
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 0, '2025-04-01', @new_pid, @base_enc + 0, 'phuang', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
68-year-old male presenting with intermittent palpitations and dyspnea on exertion for the past 3 months. Episodes last hours to days, occurring 2-3 times weekly. Denies chest pain, syncope, or presyncope. No prior cardiac history. Social history: retired teacher, non-smoker, occasional alcohol.

ECG: Atrial fibrillation with rapid ventricular response, rate 118 bpm. Echocardiogram: LVEF 55%, moderate left atrial enlargement (4.4 cm), no valvular disease, no thrombus. CHA2DS2-VASc score: 3 (age, hypertension, male).

Labs: TSH 2.4 (normal), BMP within normal limits, CBC normal.

Assessment:
1. Atrial fibrillation, unspecified (I48.91) - new diagnosis, likely paroxysmal with persistent episodes

Plan:
- Start apixaban 5 mg BID for stroke prevention (CHA2DS2-VASc >=2)
- Start metoprolol succinate 50 mg BID for rate control, target resting HR <100
- Discussed rate vs rhythm control strategy; proceeding with rate control given patient preference and moderate symptom burden
- Baseline renal and hepatic function normal, appropriate for apixaban dosing
- Follow-up in 6-8 weeks to assess rate control and medication tolerance
- Counsel on signs of bleeding with anticoagulation'
);

-- Visit 2: Psychiatry - Diagnose MDD, start sertraline
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 1, '2025-05-13', @new_pid, @base_enc + 1, 'mtorres', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
68-year-old male referred by PCP for evaluation of depressive symptoms. Reports 4-month history of persistent low mood, anhedonia, poor concentration, disrupted sleep (early morning awakening at 4 AM), and 8-pound weight loss. PHQ-9 score: 18 (moderately severe). No suicidal ideation or psychotic features. No prior psychiatric history. Recent medical history includes new diagnosis of atrial fibrillation being managed by cardiology. No other significant medical conditions. No current medications reviewed - patient states he is "on heart medications" but does not recall specifics.

Assessment:
1. Major depressive disorder, recurrent episode, moderate (F33.1) - first formal diagnosis, though patient describes a prior depressive episode in his 40s that was never treated

Plan:
- Start sertraline 50 mg daily, titrate to 100 mg after 2 weeks if tolerated
- Sertraline chosen as first-line SSRI for MDD with good safety profile
- Discussed expected timeline for response (4-6 weeks at therapeutic dose)
- Sleep hygiene counseling provided
- Safety plan reviewed - patient denies suicidal ideation
- Follow-up in 4 weeks to assess response and tolerability
- Consider therapy referral if partial response to medication'
);

-- Visit 3: Cardiology - AFib controlled, adds furosemide, no awareness of psych meds
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 2, '2025-07-08', @new_pid, @base_enc + 2, 'phuang', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up for atrial fibrillation. Patient reports improved palpitation frequency since starting metoprolol. Heart rate well-controlled. However, notes new bilateral lower extremity edema over the past 3 weeks, mild, pitting to ankles. Also reports some shortness of breath with two flights of stairs. No orthopnea or PND. Weight up 4 pounds from baseline.

ECG: Atrial fibrillation, rate 78 bpm (well controlled). BP 134/82.

Labs: BNP 180 (mildly elevated). Creatinine 1.1 (stable). Potassium 4.2.

Assessment:
1. Atrial fibrillation (I48.91) - rate well controlled on current metoprolol dose
2. Mild fluid retention with lower extremity edema - likely related to AF and diastolic dysfunction

Plan:
- Continue apixaban 5 mg BID
- Continue metoprolol 50 mg BID - good rate control achieved
- Add furosemide 20 mg daily for fluid management and edema
- Monitor potassium and renal function in 2 weeks after starting diuretic
- Dietary sodium restriction counseled (<2g/day)
- Follow-up in 3 months
- Daily weight monitoring at home, call if weight gain >3 lbs in a day'
);

-- Visit 4: Psychiatry - Sertraline at 100 mg, partial response, adds lithium
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 3, '2025-08-12', @new_pid, @base_enc + 3, 'mtorres', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up for major depressive disorder. Sertraline titrated to 100 mg daily 6 weeks ago. Patient reports partial improvement - sleep is somewhat better, appetite improved, but persistent anhedonia, low motivation, and difficulty concentrating. PHQ-9 score: 14 (moderate, down from 18). No suicidal ideation. Tolerating sertraline well, no significant side effects. Patient is eager for further improvement and open to medication adjustment. Reports he is also being treated by a cardiologist for a heart condition but states he is "just on blood thinners and a heart pill."

Assessment:
1. Major depressive disorder, recurrent, moderate (F33.1) - partial response to sertraline 100 mg after adequate trial (10 weeks). PHQ-9 improved from 18 to 14 but remains symptomatic

Plan:
- Continue sertraline 100 mg daily
- Add lithium carbonate 300 mg BID for augmentation - well-established strategy for SSRI-resistant depression
- Baseline labs obtained today: lithium level (pre-dose baseline), BMP (creatinine 1.1, normal), TSH 2.8 (normal)
- Lithium requires careful monitoring: check lithium level in 5-7 days, target therapeutic range 0.6-1.0 mEq/L
- Patient counseled on lithium: importance of adequate hydration, signs of toxicity (tremor, nausea, confusion), need for regular blood monitoring
- Patient counseled to avoid NSAIDs and ACE inhibitors which can increase lithium levels
- Follow-up in 6 weeks for response assessment and lithium level monitoring'
);

-- Visit 5: Cardiology - Notes bruising, continues all cardiac meds unchanged
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 4, '2025-10-07', @new_pid, @base_enc + 4, 'phuang', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up for atrial fibrillation. Rate control remains adequate. Patient reports some easy bruising on forearms and shins over the past 2 months, more than he considers normal. No epistaxis, melena, hematuria, or hemoptysis. Edema mildly improved on furosemide 20 mg. Weight stable. Reports feeling "a bit down" but declines to elaborate, states he is "seeing someone about that."

ECG: Atrial fibrillation, rate 72 bpm. BP 128/78. Exam notable for multiple ecchymoses on bilateral forearms, consistent with minor trauma and thin skin.

Labs: CBC: hemoglobin 13.2 (stable), platelets 210K. INR not applicable (on DOAC). Creatinine 1.1. Potassium 3.8 (slightly low on furosemide).

Assessment:
1. Atrial fibrillation (I48.91) - well controlled on current regimen
2. Easy bruising - likely multifactorial: anticoagulation with apixaban, age-related skin thinning. No evidence of major bleeding

Plan:
- Continue apixaban 5 mg BID - no indication to change; bruising is minor and not clinically significant
- Continue metoprolol 50 mg BID
- Continue furosemide 20 mg daily - edema improved
- Potassium slightly low at 3.8, likely diuretic effect. Add dietary potassium counseling, recheck in 4 weeks
- Patient not forthcoming about mood but mentions seeing another provider - will not pursue further at this visit
- Follow-up in 3 months'
);

-- Visit 6: Psychiatry - Tremor and nausea, lithium level 1.3, attributes to dose
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 5, '2025-11-18', @new_pid, @base_enc + 5, 'mtorres', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up for MDD on sertraline + lithium augmentation. Patient reports noticeable improvement in mood over the first 6 weeks on lithium (PHQ-9 had dropped to 10), but now presenting with new symptoms over the past 2-3 weeks: bilateral hand tremor (fine, most noticeable when holding a cup), intermittent nausea especially in the morning, and increased thirst and urination. Patient attributes tremor to "getting older" but wife insisted he bring it up. Denies vomiting, diarrhea, confusion, or ataxia. States he has been eating and drinking normally. Reports he is also on "water pills and blood thinners" from his cardiologist but does not recall medication names or doses.

Labs: Lithium level 1.3 mEq/L (above therapeutic range of 0.6-1.0, approaching toxic range). BMP: creatinine 1.3 (up from 1.1 at baseline), sodium 136 (low-normal), potassium 3.6. TSH 3.2 (normal).

Assessment:
1. MDD, recurrent (F33.1) - improved on lithium augmentation
2. Elevated lithium level (1.3 mEq/L) with early signs of lithium toxicity: tremor, nausea, polyuria/polydipsia. Creatinine has also risen to 1.3

Plan:
- Reduce lithium to 300 mg in the morning and 150 mg at bedtime (total 450 mg/day, down from 600 mg/day)
- The elevated lithium level may be dose-related. Patient is older with reduced renal clearance
- Emphasize adequate hydration - minimum 8 glasses of water daily
- Recheck lithium level and BMP in 1 week
- Patient counseled on signs of worsening lithium toxicity: coarse tremor, vomiting, confusion, unsteady gait - seek ER if these occur
- Note: patient mentions being on a diuretic from cardiology. Diuretics can affect lithium levels, though I do not have details on the specific medication or dose. Will continue monitoring
- Follow-up in 4 weeks'
);

-- Visit 7: Cardiology - Increases furosemide to 40 mg, unaware of lithium
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 6, '2026-01-06', @new_pid, @base_enc + 6, 'phuang', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up for atrial fibrillation. Patient presents with worsening bilateral lower extremity edema over the past 6 weeks despite furosemide 20 mg daily. Pitting edema now extending to mid-calf bilaterally. Weight up 6 pounds. Reports increased dyspnea with one flight of stairs. Sleeping with 2 pillows (new). No chest pain. Also reports some hand tremor and general fatigue that he attributes to "another medication" but does not elaborate.

ECG: Atrial fibrillation, rate 74 bpm. BP 140/86 (elevated from last visit). Exam: moderate bilateral lower extremity pitting edema, JVP mildly elevated, lungs clear.

Labs: BNP 320 (increased from 180). Creatinine 1.3. Potassium 3.5 (low). Sodium 134 (low).

Assessment:
1. Atrial fibrillation (I48.91) - rate controlled
2. Worsening fluid overload with decompensation signs - increasing edema, elevated BNP, mild orthopnea. Likely progression of diastolic heart failure in the setting of chronic AF

Plan:
- Increase furosemide from 20 mg to 40 mg daily for more aggressive diuresis
- Continue apixaban 5 mg BID
- Continue metoprolol 50 mg BID
- Strict sodium restriction (<1.5g/day), fluid restriction to 2L/day
- Recheck BMP in 1 week to monitor potassium and renal function on higher diuretic dose
- Consider echocardiogram if symptoms do not improve in 4 weeks
- Patient mentioned tremor - may be benign essential tremor or medication-related; not my area of expertise. Suggest discussing with PCP or other treating providers
- Follow-up in 5 weeks'
);

-- Visit 8: Psychiatry - Lithium toxicity, confused, severe tremor, lithium level 1.8
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 7, '2026-02-11', @new_pid, @base_enc + 7, 'mtorres', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
URGENT VISIT. 68-year-old male brought in by wife who reports progressive worsening over 3 weeks. Patient is confused and disoriented, with coarse bilateral hand tremor, unsteady gait requiring assistance, slurred speech, and persistent nausea with two episodes of vomiting this morning. Wife reports he has been increasingly lethargic and confused over the past week, initially attributed to his depression. He has been taking lithium as prescribed (reduced dose of 450 mg/day). She also reports his cardiologist recently "increased his water pill" dose approximately 5 weeks ago.

On exam: Alert but disoriented to date. Coarse action tremor bilaterally. Hyperreflexia in lower extremities. Gait ataxic. No focal neurological deficits. Mucous membranes dry.

Labs (STAT): Lithium level 1.8 mEq/L (TOXIC - above 1.5). BMP: creatinine 1.6 (acute rise from 1.3), BUN 38 (elevated), sodium 131 (hyponatremic), potassium 3.3 (low). Serum osmolality 295. Urine specific gravity 1.028 (concentrated, indicating dehydration).

Assessment:
1. Lithium toxicity - level 1.8 mEq/L with neurotoxic symptoms (confusion, coarse tremor, ataxia, hyperreflexia). This is a MEDICAL EMERGENCY
2. Dehydration with acute kidney injury (creatinine 1.6, up from 1.3) - LIKELY CAUSED by diuretic therapy. Wife confirms cardiologist increased furosemide dose approximately 5 weeks ago. Furosemide-induced volume depletion reduces renal lithium clearance, causing accumulation to toxic levels
3. Hyponatremia (131) - further impairs lithium excretion

Plan:
- HOLD lithium immediately - do not take any further doses
- URGENT: Recommend ER evaluation for IV hydration and lithium level monitoring. Given level of 1.8 with neurotoxic symptoms, patient may require admission for aggressive IV normal saline resuscitation
- Contact cardiology (Dr. Huang) URGENTLY regarding furosemide - the diuretic dose increase is the proximate cause of this lithium toxicity. Furosemide causes sodium and volume depletion, which directly reduces renal lithium clearance and causes dangerous accumulation
- THIS IS A CRITICAL CROSS-SPECIALTY COORDINATION FAILURE: lithium has a narrow therapeutic index and is extremely sensitive to volume status changes. Any diuretic adjustment in a patient on lithium requires concurrent lithium level monitoring. Neither provider was coordinating medication changes
- If lithium level does not decrease with hydration or rises above 2.0, hemodialysis may be required
- Additional concern: sertraline (SSRI) combined with apixaban (anticoagulant) increases bleeding risk via serotonergic effect on platelet function. Patient has been reporting easy bruising (per cardiology notes). This interaction should also be addressed
- After stabilization: comprehensive medication reconciliation between cardiology and psychiatry is essential before resuming any mood stabilizer'
);

-- Clinical notes form links
INSERT INTO forms (date, encounter, form_name, form_id, pid, formdir, authorized, user, groupname, provider_id) VALUES
  ('2025-04-01 09:00:00', @base_enc + 0, 'Clinical Notes', @base_form_id + 0, @new_pid, 'clinical_notes', 1, 'phuang',  'Default', @cardio_id),
  ('2025-05-13 14:00:00', @base_enc + 1, 'Clinical Notes', @base_form_id + 1, @new_pid, 'clinical_notes', 1, 'mtorres', 'Default', @psych_id),
  ('2025-07-08 10:30:00', @base_enc + 2, 'Clinical Notes', @base_form_id + 2, @new_pid, 'clinical_notes', 1, 'phuang',  'Default', @cardio_id),
  ('2025-08-12 13:00:00', @base_enc + 3, 'Clinical Notes', @base_form_id + 3, @new_pid, 'clinical_notes', 1, 'mtorres', 'Default', @psych_id),
  ('2025-10-07 09:30:00', @base_enc + 4, 'Clinical Notes', @base_form_id + 4, @new_pid, 'clinical_notes', 1, 'phuang',  'Default', @cardio_id),
  ('2025-11-18 14:30:00', @base_enc + 5, 'Clinical Notes', @base_form_id + 5, @new_pid, 'clinical_notes', 1, 'mtorres', 'Default', @psych_id),
  ('2026-01-06 10:00:00', @base_enc + 6, 'Clinical Notes', @base_form_id + 6, @new_pid, 'clinical_notes', 1, 'phuang',  'Default', @cardio_id),
  ('2026-02-11 09:00:00', @base_enc + 7, 'Clinical Notes', @base_form_id + 7, @new_pid, 'clinical_notes', 1, 'mtorres', 'Default', @psych_id);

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

SELECT '--- Verification: James Test Archer (AFib + Depression) ---' AS '';

SELECT 'Providers' AS entity, COUNT(*) AS count
FROM users WHERE username IN ('phuang', 'mtorres');

SELECT 'Patient' AS entity, COUNT(*) AS count
FROM patient_data WHERE fname = 'James' AND lname = 'Archer' AND mname = 'Test';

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
