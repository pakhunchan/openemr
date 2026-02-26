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
    </div>

    <input type="hidden" id="ai-csrf-token" value="<?php echo attr($csrfToken); ?>" />
    <input type="hidden" id="ai-patient-pid" value="<?php echo attr($pid); ?>" />
    <input type="hidden" id="ai-webroot" value="<?php echo attr($webroot); ?>" />

    <script src="<?php echo attr($webroot); ?>/interface/modules/custom_modules/oe-module-ai-assistant/public/assets/js/chat.js?v=2"></script>
</body>
</html>
