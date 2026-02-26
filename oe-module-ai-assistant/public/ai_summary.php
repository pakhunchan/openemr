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
    <style>
        .resizable-table {
            table-layout: fixed;
            width: 100%;
            max-width: 100%;
        }
        .collapse > .card-body {
            overflow: hidden;
        }
        .resizable-table th,
        .resizable-table td {
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }
        .resizable-table th {
            position: relative;
        }
        .resizable-table th::after {
            content: '';
            position: absolute;
            right: 0;
            top: 0;
            bottom: 0;
            width: 4px;
            cursor: col-resize;
            background: transparent;
        }
        .resizable-table th:hover::after {
            background: rgba(0, 0, 0, 0.1);
        }
    </style>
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
                                <table class="table table-sm table-hover mb-0 resizable-table">
                                    <thead class="thead-light">
                                        <tr>
                                            <th>Medication</th>
                                            <th>Dosage</th>
                                            <th>Requester</th>
                                            <th>Authored On</th>
                                            <th>Status</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        <tr>
                                            <td>lisinopril 10 MG Oral Tablet</td>
                                            <td>Take one tablet by mouth once daily</td>
                                            <td>Dr. Smith</td>
                                            <td>2026-02-24</td>
                                            <td><span class="badge badge-success">active</span></td>
                                        </tr>
                                        <tr>
                                            <td>metformin hydrochloride 500 MG Oral Tablet</td>
                                            <td>Take one tablet by mouth twice daily with meals</td>
                                            <td>Dr. Smith</td>
                                            <td>2026-02-24</td>
                                            <td><span class="badge badge-success">active</span></td>
                                        </tr>
                                        <tr>
                                            <td>atorvastatin calcium 20 MG Oral Tablet</td>
                                            <td>Take one tablet by mouth at bedtime</td>
                                            <td>Dr. Patel</td>
                                            <td>2026-02-24</td>
                                            <td><span class="badge badge-success">active</span></td>
                                        </tr>
                                        <tr>
                                            <td>Amoxicillin 500 MG Oral Tablet</td>
                                            <td>&mdash;</td>
                                            <td>&mdash;</td>
                                            <td>2025-04-13</td>
                                            <td><span class="badge badge-secondary">completed</span></td>
                                        </tr>
                                        <tr>
                                            <td>Acetaminophen 160 MG Chewable Tablet</td>
                                            <td>&mdash;</td>
                                            <td>&mdash;</td>
                                            <td>2025-04-13</td>
                                            <td><span class="badge badge-secondary">completed</span></td>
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
                            <div class="card-body small p-0">
                                <table class="table table-sm table-hover mb-0 resizable-table">
                                    <thead class="thead-light">
                                        <tr>
                                            <th>Allergen</th>
                                            <th>Reaction</th>
                                            <th>Criticality</th>
                                            <th>Status</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        <tr>
                                            <td>Penicillin V</td>
                                            <td>Hives</td>
                                            <td><span class="badge badge-danger">high</span></td>
                                            <td><span class="badge badge-success">active</span></td>
                                        </tr>
                                        <tr>
                                            <td>Aspirin</td>
                                            <td>Severe</td>
                                            <td><span class="badge badge-danger">high</span></td>
                                            <td><span class="badge badge-success">active</span></td>
                                        </tr>
                                        <tr>
                                            <td>Latex (substance)</td>
                                            <td>Mild</td>
                                            <td><span class="badge badge-success">low</span></td>
                                            <td><span class="badge badge-success">active</span></td>
                                        </tr>
                                        <tr>
                                            <td>Fish (substance)</td>
                                            <td>Moderate</td>
                                            <td><span class="badge badge-success">low</span></td>
                                            <td><span class="badge badge-success">active</span></td>
                                        </tr>
                                    </tbody>
                                </table>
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
                            <div class="card-body small p-0">
                                <table class="table table-sm table-hover mb-0 resizable-table">
                                    <thead class="thead-light">
                                        <tr>
                                            <th>Condition</th>
                                            <th>Onset Date</th>
                                            <th>Resolved Date</th>
                                            <th>Status</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        <tr>
                                            <td>Essential hypertension (disorder)</td>
                                            <td>2014-12-05</td>
                                            <td>&mdash;</td>
                                            <td><span class="badge badge-success">active</span></td>
                                        </tr>
                                        <tr>
                                            <td>Prediabetes (finding)</td>
                                            <td>2014-09-05</td>
                                            <td>&mdash;</td>
                                            <td><span class="badge badge-success">active</span></td>
                                        </tr>
                                        <tr>
                                            <td>Body mass index 30+ - obesity (finding)</td>
                                            <td>2014-09-05</td>
                                            <td>&mdash;</td>
                                            <td><span class="badge badge-success">active</span></td>
                                        </tr>
                                        <tr>
                                            <td>Acute viral pharyngitis (disorder)</td>
                                            <td>2025-01-15</td>
                                            <td>2025-01-28</td>
                                            <td><span class="badge badge-secondary">inactive</span></td>
                                        </tr>
                                        <tr>
                                            <td>Social isolation (finding)</td>
                                            <td>2002-11-22</td>
                                            <td>2020-01-03</td>
                                            <td><span class="badge badge-secondary">inactive</span></td>
                                        </tr>
                                    </tbody>
                                </table>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </div>
    <script>
        (function () {
            function initResizable(table) {
                if (table.dataset.resizeInit) return;
                table.dataset.resizeInit = '1';

                var headers = Array.from(table.querySelectorAll('th'));
                var tableWidth = table.getBoundingClientRect().width;

                // Capture raw widths, then normalize so they sum to exactly the table width
                var rawWidths = headers.map(function (th) {
                    return th.getBoundingClientRect().width;
                });
                var rawTotal = rawWidths.reduce(function (sum, w) { return sum + w; }, 0);

                headers.forEach(function (th, i) {
                    th.style.width = (rawWidths[i] / rawTotal * tableWidth) + 'px';
                });

                headers.forEach(function (th, i) {
                    th.addEventListener('mousedown', function (e) {
                        var rect = th.getBoundingClientRect();
                        if (e.clientX < rect.right - 4) return;

                        var startX = e.clientX;
                        var startWidth = th.getBoundingClientRect().width;
                        var nextTh = headers[i + 1];
                        var nextWidth = nextTh ? nextTh.getBoundingClientRect().width : 0;
                        e.preventDefault();

                        function onMouseMove(e) {
                            var delta = e.clientX - startX;
                            var newWidth = startWidth + delta;
                            var newNextWidth = nextWidth - delta;
                            if (newWidth > 30 && (!nextTh || newNextWidth > 30)) {
                                th.style.width = newWidth + 'px';
                                if (nextTh) nextTh.style.width = newNextWidth + 'px';
                            }
                        }

                        function onMouseUp() {
                            document.removeEventListener('mousemove', onMouseMove);
                            document.removeEventListener('mouseup', onMouseUp);
                        }

                        document.addEventListener('mousemove', onMouseMove);
                        document.addEventListener('mouseup', onMouseUp);
                    });
                });
            }

            // Initialize when collapse sections are shown (tables start hidden, so offsetWidth=0 at load)
            $('.collapse').on('shown.bs.collapse', function () {
                var table = this.querySelector('.resizable-table');
                if (table) initResizable(table);
            });
        })();
    </script>
</body>
</html>
