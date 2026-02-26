<?php

/**
 * AI Assistant Module Configuration Page
 *
 * @package   OpenEMR
 * @link      https://www.open-emr.org
 * @license   https://github.com/openemr/openemr/blob/master/LICENSE GNU General Public License 3
 */

require_once dirname(__FILE__, 4) . '/globals.php';

use OpenEMR\Common\Csrf\CsrfUtils;
use OpenEMR\Core\ModulesClassLoader;

$classLoader = new ModulesClassLoader($GLOBALS['fileroot']);
$classLoader->registerNamespaceIfNotExists(
    "OpenEMR\\Modules\\AiAssistant\\",
    __DIR__ . DIRECTORY_SEPARATOR . 'src'
);

$module_config = 1;

// Handle save
if ($_SERVER['REQUEST_METHOD'] === 'POST' && CsrfUtils::verifyCsrfToken($_POST['csrf_token_form'] ?? '')) {
    sqlStatement("DELETE FROM `globals` WHERE `gl_name` = 'oe_ai_agent_url'");
    sqlStatement(
        "INSERT INTO `globals` (`gl_name`, `gl_value`) VALUES (?, ?)",
        ['oe_ai_agent_url', $_POST['agent_url'] ?? 'http://host.docker.internal:8000']
    );
    $saved = true;
}

$currentUrl = $GLOBALS['oe_ai_agent_url'] ?? 'http://host.docker.internal:8000';
$csrf = CsrfUtils::collectCsrfToken();
?>
<h3>AI Assistant Configuration</h3>
<?php if (!empty($saved)) : ?>
    <div class="alert alert-success">Settings saved.</div>
<?php endif; ?>
<form method="POST">
    <input type="hidden" name="csrf_token_form" value="<?php echo attr($csrf); ?>" />
    <div class="form-group">
        <label for="agent_url">AI Agent URL</label>
        <input type="text" class="form-control" name="agent_url" id="agent_url"
               value="<?php echo attr($currentUrl); ?>" />
        <small class="form-text text-muted">URL of the Python AI agent (e.g., http://host.docker.internal:8000)</small>
    </div>
    <button type="submit" class="btn btn-primary mt-2">Save</button>
</form>
<?php exit; ?>
