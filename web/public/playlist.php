<?php
error_reporting(E_ALL & ~E_NOTICE & ~E_DEPRECATED & ~E_STRICT);
ini_set('display_errors', '0');
ini_set('log_errors', '1');
ini_set('error_log', '/var/log/php-sites/fm.faero.top.log');

$format = isset($_GET['format']) ? strtolower(trim($_GET['format'])) : '';
$uri = $_SERVER['REQUEST_URI'] ?? '';
$isPls = ($format === 'pls' || stripos($uri, '.pls') !== false);
$isIE6 = (bool)preg_match('/MSIE 6\./i', $_SERVER['HTTP_USER_AGENT'] ?? '');
$disposition = $isIE6 ? 'attachment' : 'inline';
$streamUrl = getenv('FM_STREAM_URL') ?: 'http://potok.faero.top/';
$coverUrl = (getenv('FM_SITE_URL') ?: 'http://fm.faero.top') . '/files/Cover.png';
$statusFile = __DIR__ . '/cache/current_status.json';
$statusData = [];
if (file_exists($statusFile) && time() - filemtime($statusFile) < 15) {
    $statusData = json_decode(@file_get_contents($statusFile), true) ?: [];
}
if (empty($statusData['artist']) || empty($statusData['title'])) {
    $ch = curl_init('http://127.0.0.1:7492/api/nowplaying/1');
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_TIMEOUT, 1);
    curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 1);
    $response = curl_exec($ch);
    curl_close($ch);
    $nowPlaying = $response ? json_decode($response, true) : null;
    if (!empty($nowPlaying['now_playing']['song'])) {
        $statusData['artist'] = $nowPlaying['now_playing']['song']['artist'] ?? '';
        $statusData['title'] = $nowPlaying['now_playing']['song']['title'] ?? '';
    }
}
$artist = trim($statusData['artist'] ?? '');
$title = trim($statusData['title'] ?? '');
$trackName = ($artist !== '' && $title !== '')
    ? str_replace(["\r", "\n"], ' ', $artist . ' — ' . $title)
    : 'FaeroFM - old hits. Good memories.';

header("Access-Control-Allow-Origin: *");
header($isIE6 ? "Cache-Control: private, max-age=300" : "Cache-Control: no-cache, no-store, must-revalidate");
header("Vary: User-Agent");

if ($isPls) {
    header("Content-Type: audio/x-scpls; charset=utf-8");
    header("Content-Disposition: " . $disposition . "; filename=\"FaeroFM.pls\"");
    echo "[playlist]\r\n";
    echo "NumberOfEntries=1\r\n";
    echo "File1=" . $streamUrl . "\r\n";
    echo "Title1=" . $trackName . "\r\n";
    // Non-standard hints: PLS players may ignore these fields.
    echo "Album1=FaeroFM\r\n";
    echo "Cover1=" . $coverUrl . "\r\n";
    echo "Length1=-1\r\n";
    echo "Version=2\r\n";
    exit;
}

header("Content-Type: audio/x-mpegurl; charset=utf-8");
header("Content-Disposition: " . $disposition . "; filename=\"FaeroFM.m3u\"");
echo "#EXTM3U\r\n";
echo "#EXTINF:-1," . $trackName . "\r\n";
echo "#EXTALB:FaeroFM\r\n";
// EXTIMG is an optional extension: players without support can ignore it.
echo "#EXTIMG:" . $coverUrl . "\r\n";
echo $streamUrl . "\r\n";
