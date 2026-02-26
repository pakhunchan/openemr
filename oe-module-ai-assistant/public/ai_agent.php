<?php

/**
 * AI Agent - Patient Dashboard Tab
 *
 * @package   OpenEMR
 * @link      https://www.open-emr.org
 * @license   https://github.com/openemr/openemr/blob/master/LICENSE GNU General Public License 3
 */

require_once dirname(__FILE__, 5) . '/globals.php';

use OpenEMR\Common\Csrf\CsrfUtils;
use OpenEMR\Core\Header;
use OpenEMR\Menu\PatientMenuRole;
use OpenEMR\OeUI\OemrUI;

$pid = $_SESSION['pid'] ?? '';
$webroot = $GLOBALS['webroot'] ?? '';
$csrfToken = CsrfUtils::collectCsrfToken();
$ajaxUrl = $webroot . '/interface/modules/custom_modules/oe-module-ai-assistant/public/ajax.php';
?>
<html>
<head>
    <?php Header::setupHeader(); ?>
    <title><?php echo xlt('AI Agent'); ?></title>
    <?php
    $arrOeUiSettings = [
        'heading_title' => xl('AI Agent'),
        'include_patient_name' => true,
        'expandable' => false,
        'action' => "",
        'action_title' => "",
        'action_href' => "",
        'show_help_icon' => false,
        'help_file_name' => "",
    ];
    $oemr_ui = new OemrUI($arrOeUiSettings);
    ?>
</head>
<body>
    <div id="container_div" class="<?php echo $oemr_ui->oeContainer(); ?> mt-3">
        <div class="row">
            <div class="col-sm-12">
                <?php require_once("{$GLOBALS['fileroot']}/interface/patient_file/summary/dashboard_header.php"); ?>
            </div>
        </div>
        <?php
        $list_id = "ai_agent";
        $menuPatient = new PatientMenuRole();
        $menuPatient->displayHorizNavBarMenu();
        ?>
        <div class="row mt-3">
            <div class="col-sm-12">
                <div id="ai-assistant-container">
                    <div id="ai-chat-messages" style="height: calc(100vh - 350px); min-height: 300px; overflow-y: auto; border: 1px solid #ddd; border-radius: 4px; padding: 16px; margin-bottom: 10px; background: #fafafa;">
                        <p style="color: #888; font-style: italic;">Ask a question about this patient's medications, allergies, or conditions.</p>
                    </div>
                    <div style="display: flex; gap: 8px;">
                        <input type="text" id="ai-chat-input" class="form-control" placeholder="e.g. Review this patient's medication safety" autofocus />
                        <button id="ai-chat-send" class="btn btn-primary" style="white-space: nowrap;">Send</button>
                    </div>
                </div>
            </div>
        </div>

        <!-- Rich UI Demo Showcase -->
        <div class="row mt-4">
            <div class="col-sm-12">
                <h5 class="mb-3"><i class="fas fa-palette mr-1"></i> UI Component Showcase</h5>
                <p class="text-muted small mb-3">Demo of rich components available for AI agent responses.</p>

                <!-- 1. Medication Safety Card -->
                <div class="card mb-3" style="border-left: 4px solid #dc3545;">
                    <div class="card-body">
                        <div class="d-flex justify-content-between align-items-start">
                            <div>
                                <span class="badge badge-danger mr-2">High Severity</span>
                                <h6 class="d-inline mb-0">Warfarin + Aspirin Interaction</h6>
                            </div>
                            <button class="btn btn-sm btn-link p-0" data-toggle="collapse" data-target="#safetyDetail1" aria-expanded="false">
                                <i class="fas fa-chevron-down"></i>
                            </button>
                        </div>
                        <p class="text-muted small mt-2 mb-0">Concurrent use increases bleeding risk significantly.</p>
                        <div class="collapse mt-2" id="safetyDetail1">
                            <div class="card card-body bg-light small">
                                <strong>Mechanism:</strong> Warfarin inhibits vitamin K-dependent clotting factors. Aspirin inhibits platelet aggregation. Combined use synergistically increases hemorrhagic risk.<br><br>
                                <strong>Recommendation:</strong> Monitor INR more frequently. Consider alternative analgesic (acetaminophen). If combination is necessary, use lowest effective aspirin dose (81mg).
                            </div>
                        </div>
                    </div>
                </div>

                <div class="card mb-3" style="border-left: 4px solid #ffc107;">
                    <div class="card-body">
                        <div class="d-flex justify-content-between align-items-start">
                            <div>
                                <span class="badge badge-warning mr-2">Moderate</span>
                                <h6 class="d-inline mb-0">Lisinopril + Potassium Supplement</h6>
                            </div>
                            <button class="btn btn-sm btn-link p-0" data-toggle="collapse" data-target="#safetyDetail2" aria-expanded="false">
                                <i class="fas fa-chevron-down"></i>
                            </button>
                        </div>
                        <p class="text-muted small mt-2 mb-0">Risk of hyperkalemia with ACE inhibitor + potassium.</p>
                        <div class="collapse mt-2" id="safetyDetail2">
                            <div class="card card-body bg-light small">
                                <strong>Mechanism:</strong> ACE inhibitors reduce aldosterone secretion, decreasing potassium excretion. Supplemental potassium can lead to dangerous hyperkalemia.<br><br>
                                <strong>Recommendation:</strong> Monitor serum potassium levels regularly. Assess dietary potassium intake. Consider reducing or discontinuing supplement.
                            </div>
                        </div>
                    </div>
                </div>

                <div class="card mb-4" style="border-left: 4px solid #28a745;">
                    <div class="card-body">
                        <div class="d-flex justify-content-between align-items-start">
                            <div>
                                <span class="badge badge-success mr-2">Low Risk</span>
                                <h6 class="d-inline mb-0">Metformin + Atorvastatin</h6>
                            </div>
                            <button class="btn btn-sm btn-link p-0" data-toggle="collapse" data-target="#safetyDetail3" aria-expanded="false">
                                <i class="fas fa-chevron-down"></i>
                            </button>
                        </div>
                        <p class="text-muted small mt-2 mb-0">Common combination for diabetic patients. No significant interaction.</p>
                        <div class="collapse mt-2" id="safetyDetail3">
                            <div class="card card-body bg-light small">
                                <strong>Note:</strong> This is a frequently prescribed combination for patients with type 2 diabetes and hyperlipidemia. No dose adjustments needed. Continue routine monitoring of HbA1c and lipid panel.
                            </div>
                        </div>
                    </div>
                </div>

                <!-- 2. Drug Interaction Accordion -->
                <h6 class="mb-2"><i class="fas fa-exclamation-triangle text-warning mr-1"></i> Drug Interaction Details</h6>
                <div class="accordion mb-4" id="drugInteractionAccordion">
                    <div class="card">
                        <div class="card-header p-2" id="interactionHead1">
                            <button class="btn btn-link btn-sm btn-block text-left d-flex justify-content-between align-items-center" data-toggle="collapse" data-target="#interaction1" aria-expanded="true">
                                <span><span class="badge badge-danger mr-2">Severe</span> Warfarin &harr; Aspirin</span>
                                <i class="fas fa-chevron-down"></i>
                            </button>
                        </div>
                        <div id="interaction1" class="collapse show" data-parent="#drugInteractionAccordion">
                            <div class="card-body small">
                                <strong>Effect:</strong> Increased risk of major bleeding events including GI hemorrhage and intracranial bleeding.<br>
                                <strong>Evidence:</strong> Well-documented in multiple clinical studies. Risk increases 2-3x with concurrent use.<br>
                                <strong>Management:</strong> Avoid combination if possible. If required, monitor INR weekly and watch for signs of bleeding.
                            </div>
                        </div>
                    </div>
                    <div class="card">
                        <div class="card-header p-2" id="interactionHead2">
                            <button class="btn btn-link btn-sm btn-block text-left d-flex justify-content-between align-items-center collapsed" data-toggle="collapse" data-target="#interaction2" aria-expanded="false">
                                <span><span class="badge badge-warning mr-2">Moderate</span> Lisinopril &harr; Potassium</span>
                                <i class="fas fa-chevron-down"></i>
                            </button>
                        </div>
                        <div id="interaction2" class="collapse" data-parent="#drugInteractionAccordion">
                            <div class="card-body small">
                                <strong>Effect:</strong> Elevated serum potassium levels potentially leading to cardiac arrhythmias.<br>
                                <strong>Evidence:</strong> Common interaction. Risk factors include renal impairment and age > 65.<br>
                                <strong>Management:</strong> Check potassium levels at baseline and within 1 week of starting combination.
                            </div>
                        </div>
                    </div>
                    <div class="card">
                        <div class="card-header p-2" id="interactionHead3">
                            <button class="btn btn-link btn-sm btn-block text-left d-flex justify-content-between align-items-center collapsed" data-toggle="collapse" data-target="#interaction3" aria-expanded="false">
                                <span><span class="badge badge-info mr-2">Minor</span> Metformin &harr; Atorvastatin</span>
                                <i class="fas fa-chevron-down"></i>
                            </button>
                        </div>
                        <div id="interaction3" class="collapse" data-parent="#drugInteractionAccordion">
                            <div class="card-body small">
                                <strong>Effect:</strong> Minimal clinical significance. Some studies suggest statins may slightly increase blood glucose.<br>
                                <strong>Evidence:</strong> Minor effect; benefits of statin therapy outweigh the small glycemic impact.<br>
                                <strong>Management:</strong> No dose adjustments required. Continue standard monitoring.
                            </div>
                        </div>
                    </div>
                </div>

                <!-- 3. Patient Summary Quick Cards -->
                <h6 class="mb-2"><i class="fas fa-tachometer-alt mr-1"></i> Patient Summary</h6>
                <div class="row mb-4">
                    <div class="col-md-4 mb-2">
                        <div class="card border-0 shadow-sm" style="background: linear-gradient(135deg, #e3f2fd 0%, #bbdefb 100%);">
                            <div class="card-body text-center py-3">
                                <i class="fas fa-pills fa-2x text-primary mb-2"></i>
                                <h3 class="mb-0 font-weight-bold">7</h3>
                                <small class="text-muted">Active Medications</small>
                            </div>
                        </div>
                    </div>
                    <div class="col-md-4 mb-2">
                        <div class="card border-0 shadow-sm" style="background: linear-gradient(135deg, #fce4ec 0%, #f8bbd0 100%);">
                            <div class="card-body text-center py-3">
                                <i class="fas fa-allergies fa-2x text-danger mb-2"></i>
                                <h3 class="mb-0 font-weight-bold">3</h3>
                                <small class="text-muted">Known Allergies</small>
                            </div>
                        </div>
                    </div>
                    <div class="col-md-4 mb-2">
                        <div class="card border-0 shadow-sm" style="background: linear-gradient(135deg, #e8f5e9 0%, #c8e6c9 100%);">
                            <div class="card-body text-center py-3">
                                <i class="fas fa-heartbeat fa-2x text-success mb-2"></i>
                                <h3 class="mb-0 font-weight-bold">5</h3>
                                <small class="text-muted">Active Conditions</small>
                            </div>
                        </div>
                    </div>
                </div>

                <!-- 4. Alert Banners -->
                <h6 class="mb-2"><i class="fas fa-bell mr-1"></i> Clinical Alerts</h6>
                <div class="alert alert-danger d-flex align-items-center mb-2" role="alert">
                    <i class="fas fa-exclamation-circle fa-lg mr-3"></i>
                    <div>
                        <strong>Critical Interaction Detected:</strong> Warfarin + Aspirin combination requires immediate review. Bleeding risk significantly elevated.
                    </div>
                </div>
                <div class="alert alert-warning d-flex align-items-center mb-2" role="alert">
                    <i class="fas fa-exclamation-triangle fa-lg mr-3"></i>
                    <div>
                        <strong>Lab Monitoring Due:</strong> INR check overdue by 5 days. Last value: 2.8 (target 2.0-3.0).
                    </div>
                </div>
                <div class="alert alert-info d-flex align-items-center mb-2" role="alert">
                    <i class="fas fa-info-circle fa-lg mr-3"></i>
                    <div>
                        <strong>Refill Reminder:</strong> Metformin 500mg prescription expires in 7 days. Consider renewal at next visit.
                    </div>
                </div>
                <div class="alert alert-success d-flex align-items-center mb-4" role="alert">
                    <i class="fas fa-check-circle fa-lg mr-3"></i>
                    <div>
                        <strong>Compliance Good:</strong> Patient has filled all prescribed medications on schedule for the past 90 days.
                    </div>
                </div>

                <!-- 5. Medication Table -->
                <h6 class="mb-2"><i class="fas fa-table mr-1"></i> Current Medications</h6>
                <div class="table-responsive mb-4">
                    <table class="table table-striped table-bordered table-sm">
                        <thead class="thead-light">
                            <tr>
                                <th>Drug Name</th>
                                <th>Dose</th>
                                <th>Frequency</th>
                                <th>Status</th>
                            </tr>
                        </thead>
                        <tbody>
                            <tr>
                                <td><i class="fas fa-capsules text-muted mr-1"></i> Warfarin</td>
                                <td>5 mg</td>
                                <td>Once daily</td>
                                <td><span class="badge badge-success">Active</span></td>
                            </tr>
                            <tr>
                                <td><i class="fas fa-capsules text-muted mr-1"></i> Metformin</td>
                                <td>500 mg</td>
                                <td>Twice daily</td>
                                <td><span class="badge badge-success">Active</span></td>
                            </tr>
                            <tr>
                                <td><i class="fas fa-capsules text-muted mr-1"></i> Lisinopril</td>
                                <td>10 mg</td>
                                <td>Once daily</td>
                                <td><span class="badge badge-success">Active</span></td>
                            </tr>
                            <tr>
                                <td><i class="fas fa-capsules text-muted mr-1"></i> Atorvastatin</td>
                                <td>20 mg</td>
                                <td>Once daily at bedtime</td>
                                <td><span class="badge badge-success">Active</span></td>
                            </tr>
                            <tr>
                                <td><i class="fas fa-capsules text-muted mr-1"></i> Aspirin</td>
                                <td>81 mg</td>
                                <td>Once daily</td>
                                <td><span class="badge badge-warning">Under Review</span></td>
                            </tr>
                            <tr>
                                <td><i class="fas fa-capsules text-muted mr-1"></i> Amoxicillin</td>
                                <td>500 mg</td>
                                <td>Three times daily</td>
                                <td><span class="badge badge-secondary">Discontinued</span></td>
                            </tr>
                        </tbody>
                    </table>
                </div>

                <!-- 6. Progress/Status Indicators -->
                <h6 class="mb-2"><i class="fas fa-chart-bar mr-1"></i> Safety Assessment</h6>
                <div class="card mb-4">
                    <div class="card-body">
                        <div class="mb-3">
                            <div class="d-flex justify-content-between mb-1">
                                <small class="font-weight-bold">Overall Safety Score</small>
                                <small class="font-weight-bold text-warning">72%</small>
                            </div>
                            <div class="progress" style="height: 20px;">
                                <div class="progress-bar bg-warning progress-bar-striped progress-bar-animated" role="progressbar" style="width: 72%;" aria-valuenow="72" aria-valuemin="0" aria-valuemax="100">72%</div>
                            </div>
                        </div>
                        <div>
                            <div class="d-flex justify-content-between mb-1">
                                <small class="font-weight-bold">Review Completeness</small>
                                <small class="font-weight-bold text-success">95%</small>
                            </div>
                            <div class="progress" style="height: 20px;">
                                <div class="progress-bar bg-success" role="progressbar" style="width: 95%;" aria-valuenow="95" aria-valuemin="0" aria-valuemax="100">95%</div>
                            </div>
                        </div>
                    </div>
                </div>

                <!-- 7. Action Buttons -->
                <h6 class="mb-2"><i class="fas fa-mouse-pointer mr-1"></i> Quick Actions</h6>
                <div class="btn-group mb-4" role="group">
                    <button type="button" class="btn btn-primary"><i class="fas fa-shield-alt mr-1"></i> Full Safety Review</button>
                    <button type="button" class="btn btn-warning"><i class="fas fa-exchange-alt mr-1"></i> Drug Interactions</button>
                    <button type="button" class="btn btn-outline-secondary"><i class="fas fa-file-export mr-1"></i> Export Report</button>
                </div>

                <!-- 8. Collapsible Sections -->
                <h6 class="mb-2"><i class="fas fa-layer-group mr-1"></i> Detailed Sections</h6>
                <div class="mb-4">
                    <div class="card mb-2">
                        <div class="card-header p-2" style="cursor: pointer;" data-toggle="collapse" data-target="#sectionMedications">
                            <div class="d-flex justify-content-between align-items-center">
                                <span><i class="fas fa-pills text-primary mr-2"></i> <strong>Active Medications</strong></span>
                                <i class="fas fa-chevron-down"></i>
                            </div>
                        </div>
                        <div class="collapse" id="sectionMedications">
                            <div class="card-body small p-0">
                                <table class="table table-sm table-hover mb-0">
                                    <thead class="thead-light">
                                        <tr>
                                            <th>Medication</th>
                                            <th>Dose</th>
                                            <th>Frequency</th>
                                            <th>Prescriber</th>
                                            <th>Status</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        <tr>
                                            <td>Warfarin</td>
                                            <td>5 mg</td>
                                            <td>Once daily</td>
                                            <td>Dr. Smith</td>
                                            <td><span class="badge badge-success">Active</span></td>
                                        </tr>
                                        <tr>
                                            <td>Metformin</td>
                                            <td>500 mg</td>
                                            <td>Twice daily</td>
                                            <td>Dr. Patel</td>
                                            <td><span class="badge badge-success">Active</span></td>
                                        </tr>
                                        <tr>
                                            <td>Lisinopril</td>
                                            <td>10 mg</td>
                                            <td>Once daily</td>
                                            <td>Dr. Smith</td>
                                            <td><span class="badge badge-success">Active</span></td>
                                        </tr>
                                        <tr>
                                            <td>Atorvastatin</td>
                                            <td>20 mg</td>
                                            <td>Once daily at bedtime</td>
                                            <td>Dr. Patel</td>
                                            <td><span class="badge badge-success">Active</span></td>
                                        </tr>
                                        <tr class="table-warning">
                                            <td>Aspirin</td>
                                            <td>81 mg</td>
                                            <td>Once daily</td>
                                            <td>Dr. Smith</td>
                                            <td><span class="badge badge-warning">Under Review</span></td>
                                        </tr>
                                    </tbody>
                                </table>
                            </div>
                        </div>
                    </div>
                    <div class="card mb-2">
                        <div class="card-header p-2" style="cursor: pointer;" data-toggle="collapse" data-target="#sectionAllergies">
                            <div class="d-flex justify-content-between align-items-center">
                                <span><i class="fas fa-allergies text-danger mr-2"></i> <strong>Allergy Information</strong></span>
                                <i class="fas fa-chevron-down"></i>
                            </div>
                        </div>
                        <div class="collapse" id="sectionAllergies">
                            <div class="card-body small">
                                <ul class="mb-0">
                                    <li><strong>Penicillin</strong> — Rash, hives (confirmed). Severity: <span class="badge badge-danger">High</span></li>
                                    <li><strong>Sulfa drugs</strong> — Anaphylaxis (confirmed). Severity: <span class="badge badge-danger">High</span></li>
                                    <li><strong>Latex</strong> — Contact dermatitis (suspected). Severity: <span class="badge badge-warning">Moderate</span></li>
                                </ul>
                            </div>
                        </div>
                    </div>
                    <div class="card mb-2">
                        <div class="card-header p-2" style="cursor: pointer;" data-toggle="collapse" data-target="#sectionConditions">
                            <div class="d-flex justify-content-between align-items-center">
                                <span><i class="fas fa-heartbeat text-success mr-2"></i> <strong>Active Conditions</strong></span>
                                <i class="fas fa-chevron-down"></i>
                            </div>
                        </div>
                        <div class="collapse" id="sectionConditions">
                            <div class="card-body small">
                                <ul class="mb-0">
                                    <li><strong>Type 2 Diabetes Mellitus</strong> — Diagnosed 2019. HbA1c: 7.2% (last checked 2026-01-15)</li>
                                    <li><strong>Hypertension</strong> — Diagnosed 2018. BP: 138/85 mmHg (last visit)</li>
                                    <li><strong>Hyperlipidemia</strong> — Diagnosed 2020. LDL: 112 mg/dL (target &lt;100)</li>
                                    <li><strong>Atrial Fibrillation</strong> — Diagnosed 2021. On anticoagulation therapy</li>
                                    <li><strong>Osteoarthritis</strong> — Bilateral knees. Managing with physical therapy</li>
                                </ul>
                            </div>
                        </div>
                    </div>
                    <div class="card mb-2">
                        <div class="card-header p-2" style="cursor: pointer;" data-toggle="collapse" data-target="#sectionHistory">
                            <div class="d-flex justify-content-between align-items-center">
                                <span><i class="fas fa-history text-info mr-2"></i> <strong>Recent Changes</strong></span>
                                <i class="fas fa-chevron-down"></i>
                            </div>
                        </div>
                        <div class="collapse" id="sectionHistory">
                            <div class="card-body small">
                                <ul class="mb-0">
                                    <li><strong>2026-02-20:</strong> Aspirin flagged for review due to warfarin interaction</li>
                                    <li><strong>2026-02-18:</strong> Amoxicillin discontinued (course completed)</li>
                                    <li><strong>2026-02-10:</strong> Atorvastatin dose increased from 10mg to 20mg</li>
                                    <li><strong>2026-01-15:</strong> HbA1c lab result reviewed — stable at 7.2%</li>
                                </ul>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </div>

    <input type="hidden" id="ai-csrf-token" value="<?php echo attr($csrfToken); ?>" />
    <input type="hidden" id="ai-patient-pid" value="<?php echo attr($pid); ?>" />
    <input type="hidden" id="ai-webroot" value="<?php echo attr($webroot); ?>" />

    <script src="<?php echo attr($webroot); ?>/interface/modules/custom_modules/oe-module-ai-assistant/public/assets/js/chat.js?v=3"></script>
</body>
</html>
