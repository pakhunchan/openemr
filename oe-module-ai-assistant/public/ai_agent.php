<?php

/**
 * AI Agent - Patient Dashboard Tab
 *
 * @package   OpenEMR
 * @link      https://www.open-emr.org
 * @license   https://github.com/openemr/openemr/blob/master/LICENSE GNU General Public License 3
 */

require_once dirname(__FILE__, 5) . '/globals.php';
require_once("{$GLOBALS['fileroot']}/library/options.inc.php");
require_once("{$GLOBALS['fileroot']}/library/formatting.inc.php");

use OpenEMR\Common\Csrf\CsrfUtils;
use OpenEMR\Core\Header;
use OpenEMR\Menu\PatientMenuRole;
use OpenEMR\OeUI\OemrUI;

$pid = $_SESSION['pid'] ?? '';
$webroot = $GLOBALS['webroot'] ?? '';
$csrfToken = CsrfUtils::collectCsrfToken();
$modulePath = $webroot . '/interface/modules/custom_modules/oe-module-ai-assistant';

$plannerModel = 'gpt-4.1-mini';

// Medications: from prescriptions table with provider name
$medSql = "SELECT p.drug, p.drug_dosage_instructions, p.start_date, p.active,
            CONCAT(u.fname, ' ', u.lname) AS provider_name
           FROM prescriptions p
           LEFT JOIN users u ON p.provider_id = u.id
           WHERE p.patient_id = ?
           ORDER BY p.active DESC, p.date_added DESC";
$medResults = sqlStatement($medSql, [$pid]);

// Allergies: from lists table
$allergySql = "SELECT title, reaction, severity_al, enddate
               FROM lists WHERE pid = ? AND type = 'allergy'
               ORDER BY (enddate IS NOT NULL), begdate DESC";
$allergyResults = sqlStatement($allergySql, [$pid]);

// Conditions: from lists table
$condSql = "SELECT title, begdate, enddate
            FROM lists WHERE pid = ? AND type = 'medical_problem'
            ORDER BY (enddate IS NOT NULL), begdate DESC";
$condResults = sqlStatement($condSql, [$pid]);
?>
<html>
<head>
    <?php Header::setupHeader(); ?>
    <title><?php echo xlt('AI Assistant'); ?></title>
    <link rel="stylesheet" href="<?php echo attr($modulePath); ?>/public/assets/css/chat-ui.css?v=10" />
    <?php
    $arrOeUiSettings = [
        'heading_title' => xl('AI Assistant'),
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
            <div class="col-sm-2">
                <ul class="nav nav-pills flex-column ai-side-nav" role="tablist">
                    <li class="nav-item">
                        <a class="nav-link active" data-toggle="pill" href="#pane-chat" role="tab">
                            <i class="fas fa-comments"></i>
                            <span>Chat</span>
                        </a>
                    </li>
                    <li class="nav-item">
                        <a class="nav-link" data-toggle="pill" href="#pane-medications" role="tab">
                            <i class="fas fa-pills"></i>
                            <span>Medications</span>
                        </a>
                    </li>
                    <li class="nav-item">
                        <a class="nav-link" data-toggle="pill" href="#pane-allergies" role="tab">
                            <i class="fas fa-allergies"></i>
                            <span>Allergies</span>
                        </a>
                    </li>
                    <li class="nav-item">
                        <a class="nav-link" data-toggle="pill" href="#pane-conditions" role="tab">
                            <i class="fas fa-heartbeat"></i>
                            <span>Conditions</span>
                        </a>
                    </li>
                </ul>
            </div>
            <div class="col-sm-10">
                <div class="tab-content ai-tab-content">
                    <!-- Chat Pane -->
                    <div class="tab-pane fade show active" id="pane-chat" role="tabpanel">
                        <div class="chat-app">
                            <div class="chat-header">
                                <div class="chat-header__left">
                                    <i class="fas fa-robot chat-header__icon"></i>
                                    <div>
                                        <div class="chat-header__title">AI Medical Assistant</div>
                                        <div class="chat-header__subtitle">Powered by <?php echo attr($plannerModel); ?></div>
                                    </div>
                                </div>
                                <div class="chat-header__status">
                                    <span class="chat-header__dot"></span>
                                    <span class="chat-header__status-text">Online</span>
                                </div>
                            </div>

                            <div class="chat-messages-wrap">
                                <div class="chat-welcome" id="chat-welcome">
                                    <div class="chat-welcome__icon-wrap">
                                        <i class="fas fa-robot"></i>
                                    </div>
                                    <h5 class="chat-welcome__heading">How can I help?</h5>
                                    <p class="chat-welcome__subtitle text-muted">Ask me about this patient's medications, conditions, or care plan.</p>
                                    <div class="chat-suggestions">
                                        <button class="chat-suggestion" type="button">List all active medications</button>
                                        <button class="chat-suggestion" type="button">Check for adverse medication interactions</button>
                                        <button class="chat-suggestion" type="button">Verify each medication has a linked condition</button>
                                        <button class="chat-suggestion" type="button">Summarize recent clinical notes</button>
                                    </div>
                                </div>
                                <div id="chat-messages"></div>
                            </div>

                            <div id="scroll-to-bottom" class="scroll-to-bottom" title="Scroll to bottom">
                                <i class="fas fa-chevron-down"></i>
                            </div>

                            <div class="chat-input-area">
                                <textarea id="chat-input" class="chat-input" placeholder="Type your message..." rows="1"></textarea>
                                <button id="chat-send" class="chat-send-btn" disabled title="Send message">
                                    <i class="fas fa-paper-plane"></i>
                                </button>
                            </div>
                        </div>
                        <p class="chat-disclaimer"><i class="fas fa-exclamation-triangle"></i> AI can make mistakes. Always verify findings against the patient record.</p>
                        <p class="chat-privacy"><i class="fas fa-shield-alt"></i> Privacy by design: no conversation data is persisted. Chat history clears when you leave this patient.</p>
                    </div>

                    <!-- Medications Pane -->
                    <div class="tab-pane fade" id="pane-medications" role="tabpanel">
                        <div class="ai-data-table-container">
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

                    <!-- Allergies Pane -->
                    <div class="tab-pane fade" id="pane-allergies" role="tabpanel">
                        <div class="ai-data-table-container">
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

                    <!-- Conditions Pane -->
                    <div class="tab-pane fade" id="pane-conditions" role="tabpanel">
                        <div class="ai-data-table-container">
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

    <input type="hidden" id="ai-csrf-token" value="<?php echo attr($csrfToken); ?>" />
    <input type="hidden" id="ai-patient-pid" value="<?php echo attr($pid); ?>" />
    <input type="hidden" id="ai-webroot" value="<?php echo attr($webroot); ?>" />

    <script src="<?php echo attr($modulePath); ?>/public/assets/js/chat-ui.js?v=7"></script>
    <script>
        (function () {
            function initResizable(table) {
                if (table.dataset.resizeInit) return;
                table.dataset.resizeInit = '1';

                var headers = Array.from(table.querySelectorAll('th'));
                var tableWidth = table.getBoundingClientRect().width;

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

            // Initialize resizable tables when their tab pane is shown
            $('a[data-toggle="pill"]').on('shown.bs.tab', function (e) {
                var targetPane = document.querySelector(e.target.getAttribute('href'));
                if (targetPane) {
                    setTimeout(function () {
                        var table = targetPane.querySelector('.resizable-table');
                        if (table) initResizable(table);
                    }, 50);
                }
            });
        })();
    </script>
</body>
</html>
