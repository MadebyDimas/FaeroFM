<?php
declare(strict_types=1);

/** Each application owns its cookies, credentials and response policy. */
function sharedIdRequest(string $client, string $session, bool $secure, string $action,
                         array $params, string $agent): array
{
    $key = getenv('ID_CLIENT_KEY');
    if (!$key || !extension_loaded('curl')) {
        return [503, []];
    }
    $portal = $client === 'portal';
    $ch = curl_init(getenv('ID_API_URL') ?: 'http://127.0.0.1:19172/v1/account');
    $body = json_encode(compact('action', 'session', 'secure') + $params, JSON_UNESCAPED_SLASHES);
    if ($body === false) {
        return [503, []];
    }
    curl_setopt_array($ch, [
        CURLOPT_HTTPHEADER => ['Content-Type: application/json', 'X-ID-Client: '.$client,
                               'Authorization: Bearer '.$key, 'Expect:'],
        CURLOPT_POSTFIELDS => $body,
        CURLOPT_USERAGENT => substr($agent, 0, 512),
        CURLOPT_RETURNTRANSFER => true,
        CURLOPT_PROXY => '',
        CURLOPT_FOLLOWLOCATION => false,
        CURLOPT_CONNECTTIMEOUT_MS => $portal ? 500 : 400,
        CURLOPT_TIMEOUT_MS => $portal ? 6000 : 2000,
    ]);
    $response = curl_exec($ch);
    $status = curl_getinfo($ch, CURLINFO_RESPONSE_CODE);
    $result = is_string($response) ? json_decode($response, true, $portal ? 20 : 512) : null;
    if (str_starts_with($action,'app-') && is_array($result) && in_array($status,[400,404,429],true)) {
        return [$status,$result];
    }
    if (!is_array($result) || ($portal ? ($status >= 500 || $status === 401)
                                      : !in_array($status, [200, 403], true))) {
        return [503, []];
    }
    return [$status, $result];
}

function sharedAppSession(string $client): never
{
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: private, no-store');
    $action = $_POST['action'] ?? null;
    if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
        header('Allow: POST');
        $status = 405;
    } elseif (isset($_SERVER['HTTP_ORIGIN']) || isset($_SERVER['HTTP_SEC_FETCH_SITE'])) {
        $status = 403;
    } elseif (!in_array($action,['start','poll','profile','avatar','logout'],true)
        || (int)($_SERVER['CONTENT_LENGTH'] ?? 0) > 2048) {
        $status = 400;
    } else {
        $token = $_POST[$action === 'poll' ? 'ticket' : 'session'] ?? '';
        [$status,$result] = sharedIdRequest($client, is_string($token) ? $token : '',
            ($_SERVER['HTTPS'] ?? '') === 'on', 'app-'.$action,
            ['address'=>$_SERVER['REMOTE_ADDR'] ?? ''], $_SERVER['HTTP_USER_AGENT'] ?? '');
    }
    http_response_code($status);
    echo json_encode($result ?: ['error'=>$status], JSON_UNESCAPED_SLASHES);
    exit;
}
