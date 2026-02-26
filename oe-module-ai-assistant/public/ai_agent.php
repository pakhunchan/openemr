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
$modulePath = $webroot . '/interface/modules/custom_modules/oe-module-ai-assistant';
?>
<html>
<head>
    <?php Header::setupHeader(); ?>
    <title><?php echo xlt('AI Agent'); ?></title>
    <link rel="stylesheet" href="<?php echo attr($modulePath); ?>/public/assets/css/chat-ui.css?v=1" />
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
                <div class="chat-app">
                    <div class="chat-header">
                        <div class="chat-header__left">
                            <i class="fas fa-robot chat-header__icon"></i>
                            <div>
                                <div class="chat-header__title">AI Medical Assistant</div>
                                <div class="chat-header__subtitle">Powered by AI</div>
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
                            <p class="chat-welcome__subtitle text-muted">Ask me about this patient's medications, conditions, lab results, or care plan.</p>
                            <div class="chat-suggestions">
                                <button class="chat-suggestion" type="button">Review medication safety</button>
                                <button class="chat-suggestion" type="button">Summarize active conditions</button>
                                <button class="chat-suggestion" type="button">Check drug interactions</button>
                                <button class="chat-suggestion" type="button">List recent lab results</button>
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
            </div>
        </div>
    </div>

    <input type="hidden" id="ai-csrf-token" value="<?php echo attr($csrfToken); ?>" />
    <input type="hidden" id="ai-patient-pid" value="<?php echo attr($pid); ?>" />
    <input type="hidden" id="ai-webroot" value="<?php echo attr($webroot); ?>" />

    <script src="<?php echo attr($modulePath); ?>/public/assets/js/chat-ui.js?v=1"></script>
</body>
</html>
