<?php

/**
 * AI Summary - Patient Dashboard Tab
 *
 * @package   OpenEMR
 * @link      https://www.open-emr.org
 * @license   https://github.com/openemr/openemr/blob/master/LICENSE GNU General Public License 3
 */

require_once dirname(__FILE__, 5) . '/globals.php';

use OpenEMR\Core\Header;
use OpenEMR\Menu\PatientMenuRole;
use OpenEMR\OeUI\OemrUI;
?>
<html>
<head>
    <?php Header::setupHeader(); ?>
    <title><?php echo xlt('AI Summary'); ?></title>
    <?php
    $arrOeUiSettings = [
        'heading_title' => xl('AI Summary'),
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
        $list_id = "ai_summary";
        $menuPatient = new PatientMenuRole();
        $menuPatient->displayHorizNavBarMenu();
        ?>
        <div class="row mt-3">
            <div class="col-sm-12">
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
                </div>
            </div>
        </div>
    </div>
</body>
</html>
