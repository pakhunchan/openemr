<?php

/**
 * AI Summary - Patient Dashboard Tab
 *
 * @package   OpenEMR
 * @link      https://www.open-emr.org
 * @license   https://github.com/openemr/openemr/blob/master/LICENSE GNU General Public License 3
 */

require_once dirname(__FILE__, 5) . '/globals.php';
require_once("{$GLOBALS['fileroot']}/library/options.inc.php");
require_once("{$GLOBALS['fileroot']}/library/formatting.inc.php");

use OpenEMR\Core\Header;
use OpenEMR\Menu\PatientMenuRole;
use OpenEMR\OeUI\OemrUI;

// Medications: from prescriptions table with provider name
$medSql = "SELECT p.drug, p.drug_dosage_instructions, p.start_date, p.active,
            CONCAT(u.fname, ' ', u.lname) AS provider_name
           FROM prescriptions p
           LEFT JOIN users u ON p.provider_id = u.id
           WHERE p.patient_id = ?
           ORDER BY p.date_added DESC";
$medResults = sqlStatement($medSql, [$pid]);

// Allergies: from lists table
$allergySql = "SELECT title, reaction, severity_al, enddate
               FROM lists WHERE pid = ? AND type = 'allergy'
               ORDER BY begdate DESC";
$allergyResults = sqlStatement($allergySql, [$pid]);

// Conditions: from lists table
$condSql = "SELECT title, begdate, enddate
            FROM lists WHERE pid = ? AND type = 'medical_problem'
            ORDER BY begdate DESC";
$condResults = sqlStatement($condSql, [$pid]);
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
                                            <th style="width: 28%">Medication</th>
                                            <th style="width: 30%">Dosage</th>
                                            <th style="width: 17%">Requester</th>
                                            <th style="width: 15%">Authored On</th>
                                            <th style="width: 10%">Status</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        <?php
                                        $medCount = 0;
                                        while ($row = sqlFetchArray($medResults)) {
                                            $medCount++;
                                            $status = $row['active'] ? 'active' : 'completed';
                                            $badgeClass = $row['active'] ? 'badge-success' : 'badge-secondary';
                                            $dosage = !empty($row['drug_dosage_instructions']) ? text($row['drug_dosage_instructions']) : '&mdash;';
                                            $provider = !empty(trim($row['provider_name'] ?? '')) ? text($row['provider_name']) : '&mdash;';
                                            $startDate = !empty($row['start_date']) ? text(oeFormatShortDate($row['start_date'])) : '&mdash;';
                                            ?>
                                        <tr>
                                            <td><?php echo text($row['drug']); ?></td>
                                            <td><?php echo $dosage; ?></td>
                                            <td><?php echo $provider; ?></td>
                                            <td><?php echo $startDate; ?></td>
                                            <td><span class="badge <?php echo $badgeClass; ?>"><?php echo text($status); ?></span></td>
                                        </tr>
                                        <?php } ?>
                                        <?php if ($medCount === 0) { ?>
                                        <tr><td colspan="5" class="text-center text-muted py-3"><?php echo xlt('No records found'); ?></td></tr>
                                        <?php } ?>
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
                                            <th style="width: 35%">Allergen</th>
                                            <th style="width: 30%">Reaction</th>
                                            <th style="width: 25%">Severity</th>
                                            <th style="width: 10%">Status</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        <?php
                                        $allergyCount = 0;
                                        $highSeverities = ['severe', 'life_threatening_severity', 'fatal'];
                                        while ($row = sqlFetchArray($allergyResults)) {
                                            $allergyCount++;
                                            $status = empty($row['enddate']) ? 'active' : 'inactive';
                                            $statusBadge = empty($row['enddate']) ? 'badge-success' : 'badge-secondary';
                                            $reactionText = !empty($row['reaction']) ? getListItemTitle('reaction', $row['reaction']) : '';
                                            $severityText = !empty($row['severity_al']) ? getListItemTitle('severity_ccda', $row['severity_al']) : '';
                                            $severityBadge = in_array($row['severity_al'], $highSeverities) ? 'badge-danger' : 'badge-success';
                                            ?>
                                        <tr>
                                            <td><?php echo text($row['title']); ?></td>
                                            <td><?php echo !empty($reactionText) ? text($reactionText) : '&mdash;'; ?></td>
                                            <td><?php echo !empty($severityText) ? '<span class="badge ' . $severityBadge . '">' . text($severityText) . '</span>' : '&mdash;'; ?></td>
                                            <td><span class="badge <?php echo $statusBadge; ?>"><?php echo text($status); ?></span></td>
                                        </tr>
                                        <?php } ?>
                                        <?php if ($allergyCount === 0) { ?>
                                        <tr><td colspan="4" class="text-center text-muted py-3"><?php echo xlt('No records found'); ?></td></tr>
                                        <?php } ?>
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
                                            <th style="width: 50%">Condition</th>
                                            <th style="width: 20%">Onset Date</th>
                                            <th style="width: 20%">Resolved Date</th>
                                            <th style="width: 10%">Status</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        <?php
                                        $condCount = 0;
                                        while ($row = sqlFetchArray($condResults)) {
                                            $condCount++;
                                            $status = empty($row['enddate']) ? 'active' : 'inactive';
                                            $statusBadge = empty($row['enddate']) ? 'badge-success' : 'badge-secondary';
                                            $onsetDate = !empty($row['begdate']) ? text(oeFormatShortDate($row['begdate'])) : '&mdash;';
                                            $resolvedDate = !empty($row['enddate']) ? text(oeFormatShortDate($row['enddate'])) : '&mdash;';
                                            ?>
                                        <tr>
                                            <td><?php echo text($row['title']); ?></td>
                                            <td><?php echo $onsetDate; ?></td>
                                            <td><?php echo $resolvedDate; ?></td>
                                            <td><span class="badge <?php echo $statusBadge; ?>"><?php echo text($status); ?></span></td>
                                        </tr>
                                        <?php } ?>
                                        <?php if ($condCount === 0) { ?>
                                        <tr><td colspan="4" class="text-center text-muted py-3"><?php echo xlt('No records found'); ?></td></tr>
                                        <?php } ?>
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
