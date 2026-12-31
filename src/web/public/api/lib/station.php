<?php
// Only validated station names are used inside legacy inline scripts and playlists.
$stationLabel = getenv('FM_NAME') ?: 'FaeroFM';
if (!preg_match('/^[\pL\pN][\pL\pN ._+()-]{0,63}$/uD', $stationLabel)) $stationLabel = 'Radio';
define('FM_NAME', $stationLabel);
define('FM_DESCRIPTION', getenv('FM_DESCRIPTION') ?: FM_NAME);
define('FM_SITE', getenv('FM_SITE_URL') ?: 'http://127.0.0.1:8080');
define('FM_STREAM', getenv('FM_STREAM_URL') ?: FM_SITE.'/radio.mp3');
define('FM_ID', getenv('FM_ACCOUNT_URL') ?: '');
define('FM_SUGGEST_URL', !getenv('FM_STANDALONE') && FM_ID ? (getenv('FM_SUGGEST_URL') ?: '') : '');
foreach (['FM_BITRATE'=>192, 'FM_REQUEST_MINUTES'=>20, 'FM_REPEAT_MINUTES'=>60, 'FM_GLOBAL_COOLDOWN'=>0] as $setting=>$default) {
    $configured = getenv($setting);
    if (!defined($setting)) define($setting, is_string($configured) && ctype_digit($configured) ? (int)$configured : $default);
}
unset($setting, $configured, $default);
function fmEsc($s) { return htmlspecialchars($s, ENT_QUOTES, 'UTF-8'); }
function fmPublicStream() { return getenv('FM_STANDALONE') ? FM_STREAM : preg_replace('#^https?:#', '', FM_STREAM); }
function fmLinks() {
    $links = json_decode(getenv('FM_LINKS') ?: '{}', true);
    foreach (is_array($links) ? $links : [] as $label=>$url) {
        if (is_string($url) && preg_match('~^https?://~i', $url)) echo ' <a href="'.fmEsc($url).'">'.fmEsc($label).'</a> ';
    }
    foreach (['FM_CONTACT'=>'Связаться', 'FM_COMMUNITY'=>'Сообщество'] as $key=>$label) {
        $url = getenv($key);
        if ($url && preg_match('~^(https?://|mailto:)~i', $url)) echo ' <a href="'.fmEsc($url).'">'.$label.'</a> ';
    }
}
