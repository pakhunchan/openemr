<?php

/**
 * AI Assistant AJAX endpoint
 *
 * @package   OpenEMR
 * @link      https://www.open-emr.org
 * @license   https://github.com/openemr/openemr/blob/master/LICENSE GNU General Public License 3
 */

require_once dirname(__FILE__, 5) . '/globals.php';

use OpenEMR\Common\Csrf\CsrfUtils;
use OpenEMR\Common\Uuid\UuidRegistry;

header('Content-Type: application/json');

$csrfToken = $_POST['csrf_token_form'] ?? '';
if (!CsrfUtils::verifyCsrfToken($csrfToken)) {
    http_response_code(403);
    echo json_encode(['success' => false, 'error' => 'CSRF verification failed']);
    exit;
}

$action = $_POST['action'] ?? '';
$pid = $_SESSION['pid'] ?? '';

if ($action === 'chat') {
    $message = $_POST['message'] ?? '';
    $agentUrl = $GLOBALS['oe_ai_agent_url'] ?? 'http://host.docker.internal:8000';

    // Get patient UUID from PID
    $patientRow = sqlQuery("SELECT uuid FROM patient_data WHERE pid = ?", [$pid]);
    $patientUuid = $patientRow['uuid'] ?? '';
    $patientUuidStr = $patientUuid ? UuidRegistry::uuidToString($patientUuid) : '';

    $ch = curl_init($agentUrl . '/api/chat');
    curl_setopt_array($ch, [
        CURLOPT_POST => true,
        CURLOPT_HTTPHEADER => ['Content-Type: application/json'],
        CURLOPT_POSTFIELDS => json_encode([
            'patient_id' => $patientUuidStr,
            'message' => $message,
            'session_id' => session_id(),
        ]),
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_TIMEOUT => 50,
        CURLOPT_CONNECTTIMEOUT => 5,
        CURLOPT_SSL_VERIFYPEER => false,
    ]);
    $result = curl_exec($ch);
    $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    $error = curl_error($ch);
    curl_close($ch);

    if ($error) {
        echo json_encode([
            'success' => false,
            'error' => "AI agent is not available. Please check that the agent service is running. ($error)",
        ]);
        exit;
    }

    $data = json_decode($result, true);
    if ($httpCode === 200 && isset($data['response'])) {
        echo json_encode([
            'success' => true,
            'response' => $data['response'],
        ]);
    } else {
        $errorMsg = $data['error'] ?? $data['detail'] ?? "Agent returned HTTP $httpCode";
        echo json_encode([
            'success' => false,
            'error' => $errorMsg,
        ]);
    }
    exit;
}

http_response_code(400);
echo json_encode(['success' => false, 'error' => 'Unknown action']);
exit;
