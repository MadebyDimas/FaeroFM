<?php
declare(strict_types=1);

/** Each application owns its cookies, credentials and response policy. */
function sharedIdRequest(string $client, string $session, bool $secure, string $action,
                         array $params, string $agent): array
{
    $key = getenv('ID_CLIENT_KEY');
    $endpoint = getenv('ID_API_URL');
    if (!$key || !$endpoint || !extension_loaded('curl')) {
        return [503, []];
    }
    $portal = $client === 'portal';
    $ch = curl_init($endpoint);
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
    if (!is_array($result) || ($portal ? ($status >= 500 || $status === 401)
                                      : !in_array($status, [200, 403], true))) {
        return [503, []];
    }
    return [$status, $result];
}
