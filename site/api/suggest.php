<?php
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');
header('X-Frame-Options: DENY');
function fail_suggestion($code) {
    http_response_code($code);
    echo '{"ok":false}';
    exit;
}
if ($_SERVER['REQUEST_METHOD'] !== 'POST') fail_suggestion(405);
if (isset($_SERVER['HTTP_ORIGIN']) && $_SERVER['HTTP_ORIGIN'] !== 'https://fm.faero.top') fail_suggestion(403);
if (isset($_SERVER['CONTENT_LENGTH']) && (int) $_SERVER['CONTENT_LENGTH'] > 4096) fail_suggestion(413);
session_set_cookie_params(0, '/', '', true, true);
session_start();
$expected = isset($_SESSION['song_csrf']) ? $_SESSION['song_csrf'] : '';
session_write_close();
if (!isset($_POST['csrf']) || !is_string($_POST['csrf']) || $expected === '' || !hash_equals($expected, $_POST['csrf'])) fail_suggestion(403);
if (!isset($_POST['song']) || !is_string($_POST['song'])) fail_suggestion(400);
$song = trim($_POST['song']);
if ($song === '' || !preg_match('//u', $song) || mb_strlen($song, 'UTF-8') > 200 || preg_match('/[\x00-\x1F\x7F]/', $song)) fail_suggestion(400);
$secretFile = '/home/faero-fm/song-api-secret';
if (!is_readable($secretFile)) fail_suggestion(503);
$secret = trim(file_get_contents($secretFile));
if ($secret === '') fail_suggestion(503);
$path = dirname($secretFile) . '/song-suggestion-ratelimit.json';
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
$limits[$key] = $now;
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
    CURLOPT_POSTFIELDS => json_encode(array('song' => $song, 'ip' => $ip), JSON_UNESCAPED_UNICODE)
));
$response = curl_exec($ch);
$status = curl_getinfo($ch, CURLINFO_HTTP_CODE);
curl_close($ch);
if ($status === 403) fail_suggestion(403);
if ($response === false || $status !== 200) fail_suggestion(503);
echo '{"ok":true}';
