<?php
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');
header('X-Frame-Options: DENY');
function fail_suggestion($code, $reason = 'error') {
    http_response_code($code);
    echo json_encode(array('ok' => false, 'reason' => $reason));
    exit;
}
if ($_SERVER['REQUEST_METHOD'] !== 'POST') fail_suggestion(405);
require_once __DIR__.'/lib/account.php';
if (isset($_SERVER['HTTP_ORIGIN']) && $_SERVER['HTTP_ORIGIN'] !== fmScheme().'://fm.faero.top') fail_suggestion(403);
if (isset($_SERVER['CONTENT_LENGTH']) && (int) $_SERVER['CONTENT_LENGTH'] > 4096) fail_suggestion(413);
if (isset($_POST['app_session'])) {
    $token = $_POST['app_session'];
    if (!is_string($token) || !preg_match('/^app_[a-f0-9]{64}$/D',$token)) fail_suggestion(403,'session');
    require_once dirname(__DIR__,2).'/app/shared/id-http.php';
    [$accountStatus,$result] = sharedIdRequest('fm',$token,fmScheme()==='https','app-profile',[],$_SERVER['HTTP_USER_AGENT'] ?? '');
    $identity = $result['identity'] ?? null;
    if ($accountStatus !== 200 || !$identity) fail_suggestion(403,'account');
} else {
    [$accountStatus,$identity] = fmProfile();
    if (!$identity) fail_suggestion($accountStatus,'account');
    $expected = hash_hmac('sha256','song-suggestion',fmToken('Session'));
    if (!isset($_POST['csrf']) || !is_string($_POST['csrf']) || $expected === '' || !hash_equals($expected, $_POST['csrf'])) fail_suggestion(403, 'session');
}
if (!isset($_POST['song']) || !is_string($_POST['song'])) fail_suggestion(400);
$song = trim($_POST['song']);
if ($song === '' || !preg_match('//u', $song) || mb_strlen($song, 'UTF-8') > 200 || preg_match('/[\x00-\x1F\x7F]/', $song)) fail_suggestion(400);
$secretFile = '/etc/fm.faero.top/song-api-secret';
if (!is_readable($secretFile)) fail_suggestion(503);
$secret = trim(file_get_contents($secretFile));
if ($secret === '') fail_suggestion(503);
$path = '/var/www/fm.faero.top/var/song-suggestion-ratelimit.json';
$fp = fopen($path, 'c+');
if (!$fp || !flock($fp, LOCK_EX)) fail_suggestion(503);
$raw = stream_get_contents($fp);
$limits = json_decode($raw, true);
if (!is_array($limits)) $limits = array();
$now = time();
foreach ($limits as $key => $ts) if ($ts < $now - 3600) unset($limits[$key]);
$ip = $_SERVER['REMOTE_ADDR'] ?? '';
if (!filter_var($ip, FILTER_VALIDATE_IP)) fail_suggestion(503);
$key = hash_hmac('sha256', $ip, $secret);
if (isset($limits[$key]) && $limits[$key] > $now - 120) {
    header('Retry-After: ' . ($limits[$key] + 120 - $now));
    flock($fp, LOCK_UN);
    fclose($fp);
    fail_suggestion(429);
}
$reservation = microtime(true);
$limits[$key] = $reservation;
rewind($fp);
ftruncate($fp, 0);
fwrite($fp, json_encode($limits));
fflush($fp);
flock($fp, LOCK_UN);
fclose($fp);
$ch = curl_init('http://10.100.0.1:18765/suggest');
curl_setopt_array($ch, array(
    CURLOPT_POST => true,
    CURLOPT_RETURNTRANSFER => true,
    CURLOPT_CONNECTTIMEOUT => 3,
    CURLOPT_TIMEOUT => 8,
    CURLOPT_HTTPHEADER => array('Content-Type: application/json', 'X-Song-Key: ' . $secret),
    CURLOPT_POSTFIELDS => json_encode([
        'song' => $song, 'ip' => $ip,
        'account' => ['nick' => $identity['nick'], 'public_id' => $identity['public_id']],
    ], JSON_UNESCAPED_UNICODE)
));
$response = curl_exec($ch);
$status = curl_getinfo($ch, CURLINFO_HTTP_CODE);
curl_close($ch);
$payload = is_string($response) ? json_decode($response, true) : null;
$blocked = $status === 403 && is_array($payload) && ($payload['reason'] ?? '') === 'blocked';
// A definite rejection did not reach Telegram. Keep the reservation on
// transport failures: the bot may have delivered despite the timeout.
if ($blocked || ($response !== false && $status >= 400 && $status < 500)) {
    $fp = fopen($path, 'c+');
    if ($fp && flock($fp, LOCK_EX)) {
        $limits = json_decode(stream_get_contents($fp), true);
        if (is_array($limits) && isset($limits[$key]) && (float)$limits[$key] === $reservation) {
            unset($limits[$key]);
            rewind($fp);
            ftruncate($fp, 0);
            fwrite($fp, json_encode($limits));
            fflush($fp);
        }
        flock($fp, LOCK_UN);
        fclose($fp);
    }
}
if ($blocked) fail_suggestion(403, 'blocked');
if ($response === false || $status !== 200 || !is_array($payload) || ($payload['ok'] ?? null) !== true) {
    fail_suggestion(503, 'uncertain');
}
echo '{"ok":true}';
