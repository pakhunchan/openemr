-- ============================================================================
-- Test Patient: Linda Test Ashton
-- Scenario: Cross-specialty coordination failure (Type 2 Diabetes + Diabetic Retinopathy)
-- ============================================================================
--
-- Two specialists (Endocrinology + Ophthalmology) treating the same patient
-- without coordinating, leading to preventable retinopathy progression:
--   - Rapid A1C reduction (10.2→6.4 in <1 year) known to worsen retinopathy
--     ("early worsening phenomenon")
--   - Steroid eye drops cause glucose spikes that confuse endocrinology
--   - Ophthalmology unaware that rapid glucose normalization is driving
--     retinal disease progression
--   - Endocrinology unaware of worsening retinopathy and steroid eye drop use
--   - 8 interleaved visits over 11 months showing preventable vision loss
--
-- Usage:
--   Local:
--     cd openemr/docker/development-easy
--     docker compose exec -T mysql mariadb -u openemr -popenemr openemr \
--       < ../../ai-agent/scripts/create_test_patient_diabetes.sql
--
--   EC2:
--     scp -i /tmp/openemr-key.pem ai-agent/scripts/create_test_patient_diabetes.sql \
--       ec2-user@35.89.121.172:/tmp/
--     ssh -i /tmp/openemr-key.pem ec2-user@35.89.121.172
--     cd /home/ec2-user/app/deploy
--     sudo docker compose exec -T mysql mariadb -u openemr -popenemr openemr \
--       < /tmp/create_test_patient_diabetes.sql
--
-- ============================================================================

-- ============================================================================
-- CLEANUP — delete existing data so script is idempotent
-- ============================================================================
SET @del_pid = (SELECT pid FROM patient_data WHERE fname='Linda' AND lname='Ashton' AND mname='Test');
DELETE FROM form_clinical_notes WHERE pid = @del_pid;
DELETE FROM forms WHERE pid = @del_pid;
DELETE FROM prescriptions WHERE patient_id = @del_pid;
DELETE FROM form_encounter WHERE pid = @del_pid;
DELETE FROM lists WHERE pid = @del_pid;
DELETE FROM patient_data WHERE pid = @del_pid;
DELETE FROM users WHERE username IN ('rfoster', 'kpark');

-- ============================================================================
-- Section 1: Providers
-- ============================================================================

INSERT INTO users (username, fname, lname, npi, authorized, active, specialty, title, facility_id)
VALUES ('rfoster', 'Rachel', 'Foster', '3344556677', 1, 1, 'Endocrinology', 'Dr.', 3);
SET @endo_id = LAST_INSERT_ID();

INSERT INTO users (username, fname, lname, npi, authorized, active, specialty, title, facility_id)
VALUES ('kpark', 'Kevin', 'Park', '7766554433', 1, 1, 'Ophthalmology', 'Dr.', 3);
SET @ophtho_id = LAST_INSERT_ID();

SELECT @endo_id AS endocrinology_provider_id, @ophtho_id AS ophthalmology_provider_id;

-- ============================================================================
-- Section 2: Patient
-- ============================================================================

SET @new_pid = (SELECT COALESCE(MAX(pid), 0) + 1 FROM patient_data);

INSERT INTO patient_data (
  pid, pubpid, fname, lname, mname, DOB, sex, date,
  title, language, street, postal_code, city, state, country_code,
  phone_home, email, race, ethnicity
) VALUES (
  @new_pid, @new_pid, 'Linda', 'Ashton', 'Test', '1970-06-28', 'Female', NOW(),
  'Ms.', 'English', '7632 Willow Creek Boulevard', '97005', 'Beaverton', 'OR', 'US',
  '503-555-0572', 'linda.dawson@example.com', 'decline_to_specify', 'decline_to_specify'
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
  ('2025-03-18', 'medical_problem', 'Type 2 diabetes mellitus with hyperglycemia',                     '2025-03-18', 'ICD10:E11.65',  1, @new_pid, 'rfoster'),
  ('2025-04-22', 'medical_problem', 'Diabetic retinopathy, moderate nonproliferative, bilateral', '2025-04-22', 'ICD10:E11.339', 1, @new_pid, 'kpark');

INSERT INTO lists (date, type, title, begdate, diagnosis, activity, pid, user, severity_al, reaction) VALUES
  (NOW(), 'allergy', 'Latex', NULL, '', 1, @new_pid, 'admin', 'mild', 'contact dermatitis');

-- ============================================================================
-- Section 5: Encounters
-- ============================================================================

INSERT INTO form_encounter (date, pid, encounter, provider_id, class_code, facility_id, reason) VALUES
  ('2025-03-18 09:00:00', @new_pid, @base_enc + 0, @endo_id,   'AMB', 3, 'Diabetes initial evaluation'),
  ('2025-04-22 10:30:00', @new_pid, @base_enc + 1, @ophtho_id, 'AMB', 3, 'Diabetic eye exam'),
  ('2025-06-10 09:30:00', @new_pid, @base_enc + 2, @endo_id,   'AMB', 3, 'Diabetes follow-up'),
  ('2025-08-05 14:00:00', @new_pid, @base_enc + 3, @ophtho_id, 'AMB', 3, 'Retinopathy follow-up'),
  ('2025-09-23 09:00:00', @new_pid, @base_enc + 4, @endo_id,   'AMB', 3, 'Diabetes follow-up'),
  ('2025-11-12 11:00:00', @new_pid, @base_enc + 5, @ophtho_id, 'AMB', 3, 'Retinopathy follow-up'),
  ('2026-01-07 09:30:00', @new_pid, @base_enc + 6, @endo_id,   'AMB', 3, 'Diabetes follow-up'),
  ('2026-02-25 10:00:00', @new_pid, @base_enc + 7, @ophtho_id, 'AMB', 3, 'Retinopathy urgent follow-up');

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
  -- Metformin 1000 MG BID - prescribed by Endocrinology (visit 1)
  (@new_pid, 'Metformin Hydrochloride 1000 MG Oral Tablet', '861004', @endo_id, @base_enc + 0,
   '2025-03-18', '1000', '60', 2, 1, 1, 1, 5, 1, 1,
   '2025-03-18 09:00:00', '2025-03-18 09:00:00', '2025-03-18', '', '',
   'First-line therapy for type 2 diabetes. Take with meals to reduce GI side effects. Titrated from 500 mg BID over 2 weeks.'),

  -- Insulin glargine 100 unit/mL - prescribed by Endocrinology (visit 1)
  (@new_pid, 'Insulin Glargine 100 UNT/ML Injectable Solution', '311041', @endo_id, @base_enc + 0,
   '2025-03-18', '100', '1', 2, 1, 9, 1, 5, 1, 1,
   '2025-03-18 09:00:00', '2025-03-18 09:00:00', '2025-03-18', '', '',
   'Basal insulin. Start at 20 units at bedtime, titrate by 2 units every 3 days to target fasting glucose 80-130 mg/dL.'),

  -- Semaglutide 1 MG weekly (THE PROBLEM DRUG) - prescribed by Endocrinology (visit 3)
  (@new_pid, 'Semaglutide 1 MG Pen Injector', '2398841', @endo_id, @base_enc + 2,
   '2025-06-10', '1', '4', 2, 1, 19, 1, 5, 1, 1,
   '2025-06-10 09:30:00', '2025-06-10 09:30:00', '2025-06-10', '', '',
   'GLP-1 receptor agonist for additional glycemic control and weight management. Inject subcutaneously once weekly. Titrated from 0.25 mg to 1 mg over 8 weeks.'),

  -- Empagliflozin 25 MG daily - prescribed by Endocrinology (visit 5)
  (@new_pid, 'Empagliflozin 25 MG Oral Tablet', '1545666', @endo_id, @base_enc + 4,
   '2025-09-23', '25', '30', 2, 1, 9, 1, 5, 1, 1,
   '2025-09-23 09:00:00', '2025-09-23 09:00:00', '2025-09-23', '', '',
   'SGLT2 inhibitor for additional glycemic control and cardiovascular/renal protection. Take in the morning. Monitor for UTI and genital yeast infections.'),

  -- Prednisolone acetate 1% ophthalmic suspension - prescribed by Ophthalmology (visit 4)
  (@new_pid, 'Prednisolone Acetate 1% Ophthalmic Suspension', '1376336', @ophtho_id, @base_enc + 3,
   '2025-08-05', '1', '1', 2, 1, 9, 1, 0, 1, 1,
   '2025-08-05 14:00:00', '2025-08-05 14:00:00', '2025-08-05', '', '',
   'Post-intravitreal injection. One drop in affected eye four times daily for 5 days after each injection. Steroid drops may temporarily elevate blood glucose.');

-- ============================================================================
-- Section 7: Clinical Notes
-- ============================================================================

-- Visit 1: Endocrinology - Diabetes diagnosis, aggressive treatment initiation
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 0, '2025-03-18', @new_pid, @base_enc + 0, 'rfoster', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
55-year-old female referred for management of newly diagnosed type 2 diabetes. Found on routine screening with fasting glucose 286 mg/dL and A1C 10.2%. Reports polyuria, polydipsia, and 12-pound unintentional weight loss over 3 months. No prior diabetes diagnosis. BMI 34.2. Family history: mother and sister with type 2 diabetes. No history of DKA. Denies visual changes, numbness, or tingling.

Labs: A1C 10.2%, fasting glucose 286, creatinine 0.8, eGFR >90, urine microalbumin/creatinine ratio 18 (normal). Lipid panel: LDL 142, HDL 38, TG 210. C-peptide 3.2 (confirms type 2).

Assessment:
1. Type 2 diabetes mellitus with hyperglycemia (E11.65) - new diagnosis, markedly uncontrolled with A1C 10.2%

Plan:
- Given markedly elevated A1C of 10.2%, initiating aggressive multi-drug therapy for rapid glucose normalization
- Start metformin 500 mg BID, titrate to 1000 mg BID over 2 weeks
- Start insulin glargine 20 units at bedtime, self-titrate by 2 units every 3 days targeting fasting glucose 80-130
- Comprehensive diabetes education: glucose monitoring, insulin injection technique, hypoglycemia recognition
- Referral to ophthalmology for baseline diabetic eye exam
- Referral to podiatry for foot evaluation
- Referral to diabetes educator and nutritionist
- Goal: A1C reduction to <7% within 6-12 months
- Recheck A1C in 3 months
- Follow-up in 6-8 weeks to assess glucose trends and medication tolerance'
);

-- Visit 2: Ophthalmology - Baseline eye exam, moderate NPDR found
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 1, '2025-04-22', @new_pid, @base_enc + 1, 'kpark', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
55-year-old female referred by endocrinology for baseline diabetic eye exam. Recently diagnosed with type 2 diabetes, A1C reported as 10.2%. No visual complaints at this time. No prior eye disease. Denies flashes, floaters, or visual field changes. Latex allergy noted - non-latex gloves used.

Exam: Best corrected visual acuity 20/25 OU. IOP 16 mmHg OU. Anterior segment: unremarkable. Dilated fundus exam: bilateral dot-blot hemorrhages, scattered microaneurysms in all four quadrants, and mild hard exudates in the macula OU. No neovascularization. No macular edema on OCT.

Assessment:
1. Moderate nonproliferative diabetic retinopathy (NPDR), bilateral (E11.339) - consistent with likely longstanding undiagnosed diabetes given severity at presentation

Plan:
- Current retinopathy is moderate NPDR without macular edema - does not require treatment at this time
- Patient informed that diabetic retinopathy is a sight-threatening complication requiring ongoing monitoring
- Noted that endocrinology is managing glucose aggressively with a current A1C of 10.2 and plans for rapid reduction
- Recommend follow-up dilated eye exam in 3-4 months to monitor for progression
- If patient achieves significant A1C reduction, will need closer monitoring - there is a known but small risk of early worsening of retinopathy with rapid glucose normalization, though the long-term benefits of glycemic control outweigh this risk
- OCT imaging at each follow-up visit to monitor for development of macular edema
- Patient counseled on symptoms requiring urgent evaluation: sudden vision loss, new floaters, or visual field deficits'
);

-- Visit 3: Endocrinology - A1C 8.1%, adds semaglutide for further reduction
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 2, '2025-06-10', @new_pid, @base_enc + 2, 'rfoster', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up for type 2 diabetes. Excellent progress on current regimen. Patient has been compliant with metformin 1000 mg BID and insulin glargine, currently at 32 units nightly. Fasting glucoses now averaging 130-160 mg/dL, down from 250-300 at diagnosis. Polyuria and polydipsia resolved. Weight down 8 pounds. No hypoglycemic episodes. No complaints.

Labs: A1C 8.1% (down from 10.2%, a 2.1-point reduction in 3 months - excellent response). Fasting glucose 148. Creatinine 0.8, eGFR >90.

Assessment:
1. Type 2 diabetes (E11.65) - significantly improved, A1C from 10.2 to 8.1% in 3 months. Excellent trajectory

Plan:
- A1C improvement is very encouraging. To continue the momentum toward target of <7%, adding GLP-1 receptor agonist
- Start semaglutide: 0.25 mg weekly x 4 weeks, then 0.5 mg x 4 weeks, then 1 mg weekly maintenance
- Semaglutide will provide additional A1C reduction (expected 1.0-1.5%) plus weight management benefits
- Continue metformin 1000 mg BID
- Continue insulin glargine 32 units, may be able to reduce as semaglutide takes effect
- Counsel on GI side effects of semaglutide (nausea, typically transient)
- Recheck A1C in 3 months - anticipate reaching near-target by then
- Patient had baseline eye exam in April - will defer to ophthalmology for follow-up schedule
- Follow-up in 3 months'
);

-- Visit 4: Ophthalmology - Retinopathy WORSENED, gives injection + steroid drops
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 3, '2025-08-05', @new_pid, @base_enc + 3, 'kpark', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up diabetic eye exam, approximately 3.5 months after baseline. Patient reports no visual complaints. States diabetes is "much better" and glucose levels are improving. Does not know her current A1C. Latex allergy noted.

Exam: Best corrected visual acuity 20/30 OD, 20/25 OS (slight decrease OD from 20/25). IOP 15 mmHg OU. Dilated fundus exam: SIGNIFICANT PROGRESSION compared to April. Bilateral: increased dot-blot hemorrhages, multiple new flame-shaped hemorrhages in OD, cotton wool spots (2 in OD, 1 in OS), and new intraretinal microvascular abnormalities (IRMA) in superior temporal quadrant OD. No neovascularization yet. OCT: new mild center-involving macular edema OD (central subfield thickness 310 microns, was 260 at baseline).

Assessment:
1. Diabetic retinopathy - PROGRESSED from moderate to severe nonproliferative diabetic retinopathy OD, moderate-severe OS. New center-involving diabetic macular edema OD
2. Progression is faster than expected over a 3.5-month interval. May reflect natural disease progression in the context of longstanding undiagnosed diabetes

Plan:
- Intravitreal anti-VEGF injection (aflibercept 2 mg) administered OD today for macular edema
- Start prednisolone acetate 1% ophthalmic suspension: 1 drop four times daily OD x 5 days post-injection
- NOTE: Prednisolone ophthalmic drops may temporarily elevate blood glucose - patient advised to monitor glucose more closely during treatment days
- Plan for monthly anti-VEGF injections x 3, then reassess
- Close monitoring for progression to proliferative diabetic retinopathy given rapid worsening
- Follow-up in 4-6 weeks with OCT to assess macular edema response
- Patient should continue working with endocrinology on glucose management, though sudden rapid correction of blood sugar can sometimes contribute to early worsening of retinopathy'
);

-- Visit 5: Endocrinology - A1C 6.8%, adds empagliflozin, delighted with progress
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 4, '2025-09-23', @new_pid, @base_enc + 4, 'rfoster', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up type 2 diabetes. Patient doing very well. Tolerating semaglutide 1 mg weekly without significant nausea. Fasting glucoses now 100-130 mg/dL most mornings. Weight down 18 pounds total from diagnosis (BMI 31.6, down from 34.2). Excellent adherence to diet and medications. Reports occasional postprandial blood glucose spikes to 200-280 that she cannot explain, occurring intermittently over the past few weeks. These episodes do not correlate with dietary indiscretion. No other concerns.

Labs: A1C 6.8% (down from 8.1% three months ago, and from 10.2% six months ago - remarkable trajectory). Fasting glucose 118. Creatinine 0.8, eGFR >90. LDL 108 (improved).

Assessment:
1. Type 2 diabetes (E11.65) - outstanding response. A1C at 6.8%, below target of 7.0%. Achieved 3.4-point A1C reduction in 6 months

Plan:
- Exceptional glycemic improvement. Patient is to be congratulated on her adherence and lifestyle changes
- Add empagliflozin 25 mg daily for additional cardiovascular and renal protection (class benefit independent of glucose lowering). Will also provide modest additional A1C reduction
- Reduce insulin glargine to 24 units (from 32) given A1C now below target to avoid hypoglycemia
- Continue metformin 1000 mg BID and semaglutide 1 mg weekly
- Regarding unexplained glucose spikes: likely dietary or stress-related. Patient advised to keep a detailed food and activity diary
- Recheck A1C in 3 months
- Follow-up in 3 months
- Note: Should follow up with ophthalmology for routine diabetic eye monitoring'
);

-- Visit 6: Ophthalmology - Retinopathy progressed to severe NPDR, second injection
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 5, '2025-11-12', @new_pid, @base_enc + 5, 'kpark', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up diabetic retinopathy. Third anti-VEGF injection (aflibercept) visit. Patient reports mildly blurred vision OD, stable OS. Reports her blood sugar "has been great" overall but had a reading of 280 mg/dL yesterday. When asked about eye drops, confirms she uses prednisolone drops after each injection as prescribed. States endocrinologist has her diabetes "well controlled now." Latex allergy noted.

Exam: BCVA 20/40 OD (worsened from 20/30), 20/25 OS. Dilated fundus: OD - severe NPDR with extensive hemorrhages, multiple cotton wool spots, prominent IRMA, and venous beading. OS - progressed to severe NPDR as well with new cotton wool spots and IRMA. OCT: macular edema OD partially responded (CST 285, down from 310) but new mild edema developing OS (CST 290).

Assessment:
1. Severe nonproliferative diabetic retinopathy, bilateral - progressing DESPITE anti-VEGF treatment. OD approaching high-risk criteria for proliferative disease
2. Bilateral diabetic macular edema - partially responsive OD, new onset OS
3. CONCERNING: The pace of retinopathy progression over the past 7 months is unusually rapid. At baseline in April, patient had moderate NPDR. Now severe NPDR bilaterally approaching proliferative disease. Glucose reading of 280 today is concerning despite patient reporting good overall control

Plan:
- Intravitreal aflibercept 2 mg administered OD and OS today
- Prednisolone acetate 1% drops: 1 drop QID x 5 days each eye post-injection
- Re-emphasize to patient that steroid eye drops may elevate blood glucose temporarily
- If retinopathy progresses to proliferative disease at next visit, will recommend panretinal photocoagulation (laser therapy)
- NOTE: The rapid progression of retinopathy in this patient is atypical for the timeframe. While the patient reports good glycemic control, the speed of progression raises the question of whether rapid glucose normalization may be contributing. Rapid A1C reduction from very high baseline is a known risk factor for early worsening of diabetic retinopathy - the phenomenon is well-documented in the DCCT and other studies. However, I do not have access to the patient current A1C or the rate of glycemic change. Would benefit from coordination with endocrinology
- Follow-up in 6-8 weeks'
);

-- Visit 7: Endocrinology - A1C 6.4%, blurry vision attributed to glucose fluctuation
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 6, '2026-01-07', @new_pid, @base_enc + 6, 'rfoster', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Follow-up type 2 diabetes. Patient reports continued excellent glucose control overall. Fasting glucoses 90-120 mg/dL. However, reports new complaint of intermittent blurry vision, particularly OD, over the past 2-3 months. States it fluctuates day to day. Also continues to have occasional unexplained blood glucose spikes to 240-280 that occur periodically for a few days at a time, then resolve. These spikes appear to correlate roughly with "every few weeks." No other complaints. Weight stable.

Labs: A1C 6.4% (down from 6.8%, continuing to improve). Fasting glucose 108. Creatinine 0.8, eGFR >90.

Assessment:
1. Type 2 diabetes (E11.65) - excellent control, A1C 6.4%. Achieved 3.8-point A1C reduction in under 10 months. Patient is at goal

Plan:
- A1C at 6.4% - consider further reducing insulin glargine to 18 units to avoid hypoglycemia risk
- Continue metformin 1000 mg BID, semaglutide 1 mg weekly, empagliflozin 25 mg daily
- Blurry vision: likely related to refractive changes from glucose normalization. As blood glucose stabilizes, lens osmolality changes causing transient refractive shifts. This typically resolves over weeks to months as glucose levels stabilize
- Regarding periodic glucose spikes: pattern is unusual. May be related to dietary events, stress, or concurrent illness. Will continue to monitor. Patient advised to keep a detailed log with any associated events or new medications
- Continue routine ophthalmology follow-up
- Recheck A1C in 3 months
- Follow-up in 3 months'
);

-- Visit 8: Ophthalmology - Proliferative DR, recommends laser, documents rapid glucose normalization
INSERT INTO form_clinical_notes (
  form_id, date, pid, encounter, user, authorized, activity,
  code, codetext, clinical_notes_type, clinical_notes_category, description
) VALUES (
  @base_form_id + 7, '2026-02-25', @new_pid, @base_enc + 7, 'kpark', 1, 1,
  'LOINC:11506-3', 'Progress Note', 'progress_note', '',
  'HPI:
Urgent follow-up for worsening diabetic retinopathy. Patient reports progressive blurred vision OD over past 6 weeks, now noticing a dark "curtain" in the upper visual field OD. Also reports new floaters bilaterally. Concerned about vision loss. States diabetes is well-controlled per endocrinologist. Latex allergy noted.

Exam: BCVA 20/60 OD (significant decline from 20/40), 20/30 OS. Dilated fundus: OD - PROLIFERATIVE diabetic retinopathy with neovascularization at disc (NVD) and neovascularization elsewhere (NVE) in superior temporal quadrant. Small preretinal hemorrhage inferior to macula. OS - severe NPDR with areas suspicious for early neovascularization. OCT: persistent macular edema OD (CST 340), worsening OS (CST 310).

Assessment:
1. PROLIFERATIVE diabetic retinopathy OD (progression from severe NPDR) with active neovascularization and preretinal hemorrhage. Severe NPDR OS approaching proliferative disease
2. Persistent bilateral diabetic macular edema despite 5 anti-VEGF injections
3. THIS CASE REPRESENTS A LIKELY EARLY WORSENING PHENOMENON: upon review, patient had A1C of 10.2% at diabetes diagnosis in March 2025. Per patient report, her endocrinologist has achieved an A1C near 6.5% currently. This represents a 3.5-4 point A1C reduction in under 12 months - an extremely rapid rate of glucose normalization. The DCCT trial and subsequent studies demonstrated that rapid A1C reduction, particularly drops >2 points in 6 months from very high baseline, significantly increases the risk of early worsening of diabetic retinopathy. This is exactly the clinical picture we are seeing

Plan:
- URGENT: panretinal photocoagulation (PRP) laser therapy OD scheduled for next week to treat proliferative disease and prevent vitreous hemorrhage and tractional retinal detachment
- Continue monthly anti-VEGF injections for macular edema
- Prednisolone drops post-injection as previously
- OS: very close monitoring; if neovascularization confirmed, will proceed with PRP OS as well
- CRITICAL COORDINATION NEEDED WITH ENDOCRINOLOGY: The pace of glycemic improvement has very likely contributed to the rapid worsening of retinopathy. While long-term glycemic control is essential, the rate of A1C reduction should have been more gradual in a patient with pre-existing retinopathy. A reduction of no more than 1-2 points per 6 months is recommended in patients with established retinopathy to minimize the early worsening effect
- Additionally, the periodic glucose spikes of 240-280 the patient reports may correspond to prednisolone ophthalmic drop use. Steroid eye drops, even topical, can cause transient systemic glucose elevation. Endocrinology should be aware of this
- This patient has suffered preventable vision loss due to lack of coordination between endocrinology and ophthalmology regarding the pace of glucose normalization
- Follow-up in 1 week for PRP treatment'
);

-- Clinical notes form links
INSERT INTO forms (date, encounter, form_name, form_id, pid, formdir, authorized, user, groupname, provider_id) VALUES
  ('2025-03-18 09:00:00', @base_enc + 0, 'Clinical Notes', @base_form_id + 0, @new_pid, 'clinical_notes', 1, 'rfoster', 'Default', @endo_id),
  ('2025-04-22 10:30:00', @base_enc + 1, 'Clinical Notes', @base_form_id + 1, @new_pid, 'clinical_notes', 1, 'kpark',   'Default', @ophtho_id),
  ('2025-06-10 09:30:00', @base_enc + 2, 'Clinical Notes', @base_form_id + 2, @new_pid, 'clinical_notes', 1, 'rfoster', 'Default', @endo_id),
  ('2025-08-05 14:00:00', @base_enc + 3, 'Clinical Notes', @base_form_id + 3, @new_pid, 'clinical_notes', 1, 'kpark',   'Default', @ophtho_id),
  ('2025-09-23 09:00:00', @base_enc + 4, 'Clinical Notes', @base_form_id + 4, @new_pid, 'clinical_notes', 1, 'rfoster', 'Default', @endo_id),
  ('2025-11-12 11:00:00', @base_enc + 5, 'Clinical Notes', @base_form_id + 5, @new_pid, 'clinical_notes', 1, 'kpark',   'Default', @ophtho_id),
  ('2026-01-07 09:30:00', @base_enc + 6, 'Clinical Notes', @base_form_id + 6, @new_pid, 'clinical_notes', 1, 'rfoster', 'Default', @endo_id),
  ('2026-02-25 10:00:00', @base_enc + 7, 'Clinical Notes', @base_form_id + 7, @new_pid, 'clinical_notes', 1, 'kpark',   'Default', @ophtho_id);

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

SELECT '--- Verification: Linda Test Ashton (Diabetes + Retinopathy) ---' AS '';

SELECT 'Providers' AS entity, COUNT(*) AS count
FROM users WHERE username IN ('rfoster', 'kpark');

SELECT 'Patient' AS entity, COUNT(*) AS count
FROM patient_data WHERE fname = 'Linda' AND lname = 'Ashton' AND mname = 'Test';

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
