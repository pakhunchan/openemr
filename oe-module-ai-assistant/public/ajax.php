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
$agentUrl = $GLOBALS['oe_ai_agent_url'] ?? 'http://host.docker.internal:8000';

if ($action === 'chat_stream') {
    // Get patient UUID from PID
    $patientRow = sqlQuery("SELECT uuid FROM patient_data WHERE pid = ?", [$pid]);
    $patientUuid = $patientRow['uuid'] ?? '';
    $patientUuidStr = $patientUuid ? UuidRegistry::uuidToString($patientUuid) : '';
    $message = $_POST['message'] ?? '';

    header('Content-Type: text/event-stream');
    header('Cache-Control: no-cache');
    header('X-Accel-Buffering: no');
    while (ob_get_level()) {
        ob_end_flush();
    }

    $ch = curl_init($agentUrl . '/api/chat/stream');
    curl_setopt_array($ch, [
        CURLOPT_POST => true,
        CURLOPT_HTTPHEADER => ['Content-Type: application/json'],
        CURLOPT_POSTFIELDS => json_encode([
            'patient_id' => $patientUuidStr,
            'message' => $message,
            'session_id' => session_id(),
        ]),
        CURLOPT_WRITEFUNCTION => function ($ch, $data) {
            echo $data;
            flush();
            return strlen($data);
        },
        CURLOPT_TIMEOUT => 55,
        CURLOPT_CONNECTTIMEOUT => 5,
        CURLOPT_SSL_VERIFYPEER => false,
    ]);
    curl_exec($ch);
    curl_close($ch);
    exit;
}

if ($action === 'chat') {
    $message = $_POST['message'] ?? '';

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
            'run_id' => $data['run_id'] ?? null,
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

if ($action === 'feedback') {
    $runId = $_POST['run_id'] ?? '';
    $score = intval($_POST['score'] ?? -1);

    if (empty($runId) || $score < 0 || $score > 1) {
        echo json_encode(['success' => false, 'error' => 'Invalid feedback parameters']);
        exit;
    }

    $ch = curl_init($agentUrl . '/api/feedback');
    curl_setopt_array($ch, [
        CURLOPT_POST => true,
        CURLOPT_HTTPHEADER => ['Content-Type: application/json'],
        CURLOPT_POSTFIELDS => json_encode([
            'run_id' => $runId,
            'score' => $score,
        ]),
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_TIMEOUT => 10,
        CURLOPT_CONNECTTIMEOUT => 5,
        CURLOPT_SSL_VERIFYPEER => false,
    ]);
    $result = curl_exec($ch);
    curl_close($ch);

    echo json_encode(['success' => true]);
    exit;
}

http_response_code(400);
echo json_encode(['success' => false, 'error' => 'Unknown action']);
exit;
