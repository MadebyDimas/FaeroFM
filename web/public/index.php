<?php
require_once __DIR__.'/api/lib/station.php';
ini_set('display_errors', '0');
error_reporting(E_ALL & ~E_NOTICE & ~E_DEPRECATED & ~E_STRICT);
ini_set('log_errors', '1');
ini_set('error_log', '/var/log/php-sites/fm.faero.top.log');

header("Cache-Control: private, no-cache, no-store, must-revalidate, max-age=0");
header("Pragma: no-cache");
header("Expires: 0");
header("Vary: User-Agent, Accept-Encoding");

// Route subpages if loaded through root index
$reqPath = parse_url(isset($_SERVER['REQUEST_URI']) ? $_SERVER['REQUEST_URI'] : '', PHP_URL_PATH);
if (in_array($reqPath, ['/account/login','/account/callback','/account/status','/account/auto'], true)) {
    require_once __DIR__.'/api/lib/account.php';
    if (!FM_ID) { http_response_code(404); exit; }
    fmAccountRoute($reqPath);
}
if ($reqPath === '/about' || $reqPath === '/about/') {
    require __DIR__ . '/about.php';
    exit;
}
if ($reqPath === '/copyright' || $reqPath === '/copyright/') {
    require __DIR__ . '/copyright.php';
    exit;
}
if ($reqPath === '/clients' || $reqPath === '/clients/' || $reqPath === '/apps' || $reqPath === '/apps/') {
    require __DIR__ . '/clients.php';
    exit;
}
if ($reqPath === '/requests' || $reqPath === '/requests/' || $reqPath === '/request' || $reqPath === '/request/' || $reqPath === '/order' || $reqPath === '/order/') {
    require __DIR__ . '/requests.php';
    exit;
}
if ($reqPath === '/apidocs' || $reqPath === '/apidocs/' || $reqPath === '/api-docs' || $reqPath === '/api-docs/' || $reqPath === '/docs' || $reqPath === '/docs/') {
    require __DIR__ . '/apidocs.php';
    exit;
}
if ($reqPath === '/suggest' || $reqPath === '/suggest/') {
    require __DIR__ . '/suggest.php';
    exit;
}
if ($reqPath !== '/' && $reqPath !== '/index.php') {
    header('Location: /', true, 302);
    exit;
}

// Detect protocol matching (HTTPS vs HTTP)
$streamUrl = fmPublicStream();
$streamHref = htmlspecialchars($streamUrl, ENT_QUOTES, 'UTF-8');
$streamLabel = htmlspecialchars(preg_replace('~^(https?:)?//~', '', rtrim($streamUrl, '/')), ENT_QUOTES, 'UTF-8');

// Browser detection for Legacy IE (IE8 and below)
if (!function_exists('is_legacy_browser')) {
    function is_legacy_browser() {
        $ua = isset($_SERVER['HTTP_USER_AGENT']) ? $_SERVER['HTTP_USER_AGENT'] : '';
        if (empty($ua)) return false;
        if (preg_match('/MSIE [1-8]\./i', $ua) || strpos($ua, 'Trident/4.0') !== false) {
            return true;
        }
        return false;
    }
}
$isLegacyIE = is_legacy_browser();

// Initial metadata fetch for server-side rendering
require_once __DIR__ . '/api/status.php';
$initArtist = FM_NAME;
$initTitle = "Загрузка эфира...";
$initAlbum = "";
$initCover = "/files/Cover.png";
$initHistory = [];
$initReqId = "";
$initRating = 0.0;
$initVotes = 0;
$initHasVoted = false;

if (function_exists('get_fm_status')) {
    $statusData = get_fm_status();
    if (!empty($statusData['artist'])) $initArtist = $statusData['artist'];
    if (!empty($statusData['title'])) $initTitle = $statusData['title'];
    if (!empty($statusData['album']) && $statusData['album'] !== 'Прямой Эфир') $initAlbum = $statusData['album'];
    if (!empty($statusData['cover'])) $initCover = $statusData['cover'];
    if (!empty($statusData['history'])) $initHistory = $statusData['history'];
    if (!empty($statusData['request_id'])) $initReqId = $statusData['request_id'];
    if (isset($statusData['rating'])) $initRating = (float)$statusData['rating'];
    if (isset($statusData['votes'])) $initVotes = (int)$statusData['votes'];
    if (!empty($statusData['has_voted'])) $initHasVoted = true;
}
?>
<!DOCTYPE html>
<!--[if lt IE 7]><html class="ua-ie ua-ie6 lt-ie7" lang="ru"><![endif]-->
<!--[if IE 7]><html class="ua-ie ua-ie7" lang="ru"><![endif]-->
<!--[if IE 8]><html class="ua-ie ua-ie8" lang="ru"><![endif]-->
<!--[if (gte IE 9)|!(IE)]><!--><html lang="ru"><!--<![endif]-->
<head>
    <meta http-equiv="Content-Type" content="text/html; charset=utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
    <title><?= FM_NAME ?></title>
    <link rel="shortcut icon" href="/icons/radio.gif?v=2" type="image/gif">
    <link rel="icon" href="/icons/radio.gif?v=2" type="image/gif">
    <meta http-equiv="X-UA-Compatible" content="IE=edge,chrome=1">
    <meta name="description" content="<?= fmEsc(FM_DESCRIPTION) ?>">
    <meta name="keywords" content="<?= FM_NAME ?>, radio, интернет радио">
    <link rel="stylesheet" type="text/css" href="/fonts/ubuntu.css?v=1">
    <link rel="stylesheet" type="text/css" href="/fonts/fira-sans-condensed.css?v=1">
    <link rel="stylesheet" type="text/css" href="/files/css/player.css?v=<?php echo time(); ?>">
    <link rel="stylesheet" type="text/css" href="/files/css/mobile.css?v=88">
    <script type="text/javascript">
        // iPadOS can report a desktop Mac user agent.
        var fmSystemVolumeOnly = /iPhone|iPad|iPod/i.test(navigator.userAgent) ||
            (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
        if (fmSystemVolumeOnly) document.documentElement.className += ' fm-system-volume';
    </script>
    <style>
        .fm-system-volume #fm-controls-box td.fm-volume-cell {
            display: none !important;
        }

        /* Star rating */
        .req-star-widget {
            display: inline-block;
            vertical-align: middle;
            line-height: 1;
        }
        .req-stars-row {
            display: inline-block;
            vertical-align: middle;
            line-height: 1;
            white-space: nowrap;
        }
        .req-star {
            font-size: 16px;
            line-height: 1;
            cursor: pointer;
            display: inline-block;
            *display: inline;
            *zoom: 1;
            padding: 0 1px;
            font-family: 'Fira Sans Condensed', 'Ubuntu', Arial, sans-serif !important;
        }
        .req-star.grey {
            color: #555555 !important;
        }
        .req-star.gold {
            color: #fcc42e !important;
        }
        .req-star img {
            cursor: pointer;
            vertical-align: middle;
        }
        .req-star-widget.req-voted .req-star,
        .req-voted .req-star,
        .req-star-widget.req-voted .req-star img,
        .req-voted .req-star img {
            cursor: default !important;
        }
        .req-star-score {
            margin-left: 6px;
            font-size: 11px;
            vertical-align: middle;
            white-space: nowrap;
        }
        .score-val {
            color: #fcc42e;
            font-weight: bold;
            font-size: 12px;
        }
        .score-count {
            color: #888888;
            font-size: 11px;
        }
        .score-none {
            color: #666666;
            font-size: 11px;
        }

        /* Square buttons */
        .cta-btn,
        button.cta-btn,
        .y-btn-grad2,
        #fm-play-btn,
        .fm-stream-btn {
            border-radius: 0 !important;
            -webkit-border-radius: 0 !important;
            -moz-border-radius: 0 !important;
        }

        /* Square buttons on mobile and desktop */
        button,
        input[type="button"],
        input[type="submit"],
        input[type="reset"],
        .cta-btn,
        button.cta-btn,
        .y-btn-grad2,
        #fm-play-btn,
        .req-btn,
        .req-top-order-btn,
        .req-search-btn,
        .req-reset-btn,
        .req-page-btn,
        .fm-stream-btn {
            -webkit-appearance: none !important;
            -moz-appearance: none !important;
            appearance: none !important;
            border-radius: 0 !important;
            -webkit-border-radius: 0 !important;
            -moz-border-radius: 0 !important;
        }

    </style>
</head>

<body>
<?php include __DIR__ . '/header.php'; ?>

                <!-- MAIN PLAYER CARD -->
                <div class="fm-player-card">
                    <table cellpadding="0" cellspacing="0" border="0" class="fm-player-table" style="width: 100%; border-collapse: collapse; margin: 0; padding: 0;">
                        <tr>
                            <!-- 250x250 COVER ART -->
                            <td valign="top" style="width: 250px; padding-right: 25px;">
                                <div class="fm-cover-border">
                                    <img id="fm-cover" class="fm-cover-img" width="246" height="246" style="<?php echo (strpos($initCover, 'Cover.png') !== false || strpos($initCover, 'Logo.png') !== false) ? 'object-fit: contain; background: #000;' : 'object-fit: cover;'; ?>" src="<?php echo htmlspecialchars($initCover, ENT_QUOTES, 'UTF-8'); ?>" alt="Обложка альбома" onerror="if (this.src.indexOf('Cover.png') === -1) { this.src='/files/Cover.png'; try { this.style.objectFit='contain'; } catch(e){} }">
                                </div>
                            </td>

                            <!-- TRACK METADATA & CONTROLS -->
                            <td valign="top" class="fm-player-info-cell" style="padding-left: 0;">

                                <!-- TRACK TITLE -->
                                <div id="fm-title" class="fm-track-title">
                                    <?php echo htmlspecialchars($initTitle, ENT_QUOTES, 'UTF-8'); ?>
                                </div>

                                <!-- ARTIST NAME -->
                                <div id="fm-artist" class="fm-track-artist">
                                    <?php echo htmlspecialchars($initArtist, ENT_QUOTES, 'UTF-8'); ?>
                                </div>

                                <!-- ALBUM NAME -->
                                <?php $hasAlbum = (!empty($initAlbum) && mb_strtolower($initAlbum, 'UTF-8') !== mb_strtolower($initArtist, 'UTF-8')); ?>
                                <div id="fm-album" class="fm-track-album" style="<?php echo $hasAlbum ? '' : 'display: none;'; ?>">
                                    <?php echo htmlspecialchars($initAlbum, ENT_QUOTES, 'UTF-8'); ?>
                                </div>

                                <!-- CONTROLS (PLAY + VOLUME) -->
                                <div id="fm-controls-box" class="fm-controls-box">
                                    <?php if ($isLegacyIE): ?>
                                        <table cellpadding="0" cellspacing="0" border="0" style="border-collapse: collapse; margin: 4px 0;">
                                            <tr>
                                                <td valign="middle" style="vertical-align: middle;">
                                                    <a href="/playlist.m3u" target="_blank" download="<?= FM_NAME ?>.m3u" class="cta-btn y-btn-grad2" style="font-size: 14px; padding: 6px 20px !important; display: inline-block; vertical-align: middle;" rel="noopener noreferrer">
                                                        Открыть эфир в плеере
                                                    </a>
                                                </td>
                                                <td valign="middle" style="vertical-align: middle; padding-left: 8px; font-size: 12px; color: #888; white-space: nowrap;">
                                                    (AIMP, WMP, VLC, etc.)
                                                </td>
                                            </tr>
                                        </table>
                                    <?php else: ?>
                                        <table cellpadding="0" cellspacing="0" border="0" style="border-collapse: collapse; margin: 4px 0;">
                                            <tr>
                                                <td valign="middle">
                                                    <button id="fm-play-btn" type="button" class="cta-btn y-btn-grad2" onclick="toggleAudio();">
                                                        Воспроизвести
                                                    </button>
                                                </td>
                                                <td valign="middle" class="fm-volume-cell" style="padding-left: 16px;">
                                                    <span class="fm-vol-lbl" style="font-size: 12px; font-weight: bold; color: #dedbd2;">Громкость:</span>
                                                    <input id="fm-vol-slider" class="fm-vol-slider" type="range" min="0" max="100" value="100" oninput="setVolume(this.value);" onchange="setVolume(this.value);" style="width: 110px; height: 16px; vertical-align: middle; margin: 0 4px; accent-color: #fcc42e;">
                                                    <span id="fm-vol-val" class="fm-vol-val" style="font-size: 12px; color: #dedbd2; width: 38px; text-align: left; display: inline-block;">100%</span>
                                                </td>
                                            </tr>
                                        </table>
                                    <?php endif; ?>
                                </div>

                                <!-- STAR RATING FOR CURRENT TRACK -->
                                <div id="fm-track-rating-box" class="fm-track-rating-box" style="margin: 8px 0 10px 0; min-height: 22px; <?php echo (empty($initReqId) || $initArtist === FM_NAME) ? 'display: none;' : ''; ?>">
                                    <div class="req-star-widget<?php echo $initHasVoted ? ' req-voted' : ''; ?>" id="fm-now-star-widget" data-request-id="<?php echo htmlspecialchars($initReqId, ENT_QUOTES, 'UTF-8'); ?>" data-rating="<?php echo $initRating; ?>" data-votes="<?php echo $initVotes; ?>" data-voted="<?php echo $initHasVoted ? '1' : '0'; ?>" title="<?php echo $initVotes > 0 ? ('Оценка: ' . number_format($initRating, 1) . ' из 5 (голосов: ' . $initVotes . ')') : 'Нет оценок. Нажмите на звезду, чтобы оценить.'; ?>">
                                        <div class="req-stars-row" onmouseleave="resetNowStars()">
                                            <span class="fm-rating-lbl" style="font-size: 11px; color: #888888; margin-right: 6px; vertical-align: middle;">Оценка трека:</span>
                                            <?php 
                                                $activeStars = ($initVotes > 0) ? (int)round($initRating) : 0;
                                                for ($s = 1; $s <= 5; $s++): 
                                                    $isGold = ($initVotes > 0 && $s <= $activeStars);
                                                    $hAttr = $initHasVoted ? '' : ' onmouseover="hoverNowStars(' . $s . ')"';
                                                    $cAttr = $initHasVoted ? '' : ' onclick="rateNowPlaying(this, ' . $s . ')"';
                                            ?>
                                                <span class="req-star <?php echo $isGold ? 'gold' : 'grey'; ?>" data-val="<?php echo $s; ?>"<?php echo $hAttr . $cAttr; ?>><img src="/files/img/star_<?php echo $isGold ? 'gold' : 'grey'; ?>.gif?v=2" srcset="/files/img/star_<?php echo $isGold ? 'gold' : 'grey'; ?>.svg?v=2 1x" width="14" height="14" class="req-star-img" alt="" style="vertical-align: middle; border: 0;"></span>
                                            <?php endfor; ?>
                                            <span class="req-star-score" id="fm-now-star-score">
                                                <?php if ($initVotes > 0): ?>
                                                    <strong class="score-val"><?php echo number_format($initRating, 1); ?></strong>
                                                    <span class="score-count">(<?php echo $initVotes; ?>)</span>
                                                <?php else: ?>
                                                    <span class="score-none">нет оценок</span>
                                                <?php endif; ?>
                                            </span>
                                        </div>
                                    </div>
                                </div>

                                <!-- RECENT TRACKS HISTORY -->
                                <div id="fm-history-box" style="margin-top: 10px; padding-top: 8px; border-top: 1px dashed #333333; <?php echo empty($initHistory) ? 'display: none;': ''; ?>">
                                    <div style="font-size: 13px; font-weight: bold; color: #dedbd2; margin-bottom: 6px;" class="fm-history-title">
                                        Недавно играли в эфире:
                                    </div>
                                    <ul id="fm-history-list" style="margin: 0; padding: 0; list-style: none; font-size: 13px; color: #dedbd2; line-height: 1.4;" class="fm-history-ul">
                                        <?php if (!empty($initHistory)): ?>
                                            <?php 
                                             $initSlice = array_slice($initHistory, 0, 3);
                                             $totalH = count($initSlice);
                                             foreach ($initSlice as $idx => $hItem): 
                                                 $borderStyle = ($idx < $totalH - 1) ? 'border-bottom: 1px dashed #222222;': '';
                                             ?>
                                                <li style="padding: 2px 0; <?php echo $borderStyle; ?>">
                                                    <span style="color: #dedbd2; font-weight: bold; margin-right: 6px;">•</span> <?php echo htmlspecialchars(display_history_track(is_array($hItem) ? $hItem['track'] : $hItem), ENT_QUOTES, 'UTF-8'); ?>
                                                </li>
                                            <?php endforeach; ?>
                                        <?php endif; ?>
                                    </ul>
                                </div>

                            </td>
                        </tr>
                    </table>
                </div>

                <!-- DASHED LINE DIVIDER -->
                <div class="dashed-cutter"></div>

                <!-- DIRECT STREAM & PLAYLISTS -->
                <div class="fm-stream-line">
                    <div class="fm-stream-part fm-stream-potok">
                        <span class="fm-stream-lbl">Прямой поток:</span>
                        <a href="<?= $streamHref ?>" target="_blank" class="fm-stream-url" rel="noopener noreferrer"><?= $streamLabel ?></a>
                        <br class="mbr"><a href="/playlist.m3u" target="_blank" download="<?= FM_NAME ?>.m3u" class="cta-btn y-btn-grad2 fm-stream-btn" rel="noopener noreferrer">M3U</a><!--[if lte IE 7]>&nbsp;<![endif]--><a href="/playlist.pls" target="_blank" download="<?= FM_NAME ?>.pls" class="cta-btn y-btn-grad2 fm-stream-btn" rel="noopener noreferrer">PLS</a>
                    </div>
                    <span class="fm-stream-sep">|</span>
                    <div class="fm-stream-part fm-stream-request">
                        <span class="fm-stream-lbl">Хотите свою песню?</span>
                        <br class="mbr"><a href="/requests" target="_blank" class="cta-btn y-btn-grad2 fm-stream-btn" rel="noopener noreferrer">Закажите её</a>
                    </div>
                </div>

                <div class="dashed-cutter"></div>

                <!-- DESCRIPTION TEXT -->
                <div class="intro-text" style="text-align: center; margin-top: 15px; margin-bottom: 15px;">
                   <?= fmEsc(FM_DESCRIPTION) ?>
                   <?php
                   $intro = dirname(__DIR__).'/app/faero/intro.php';
                   if (is_file($intro)) include $intro;
                   ?>
                </div>

                <?php include __DIR__ . '/footer.php'; ?>

            </div>
        </div>
    </div>

    <!-- AUDIO PLAYER HTML ELEMENT FOR BROWSERS -->
    <audio id="fm-audio" preload="none" style="display: none;">
        <source src="<?= $streamHref ?>" type="audio/mpeg">
        <source src="<?= $streamHref ?>" type="audio/mp3">
    </audio>

    <!-- CLIENT-SIDE ES3 JAVASCRIPT FOR METADATA POLLING & AUDIO CONTROL -->
    <script type="text/javascript">
        // Polyfill String.prototype.trim for IE6-8
        if (!String.prototype.trim) {
            String.prototype.trim = function() {
                return this.replace(/^[\s\uFEFF\xA0]+|[\s\uFEFF\xA0]+$/g, '');
            };
        }
        // Polyfill Array.prototype.indexOf for IE6-8
        if (!Array.prototype.indexOf) {
            Array.prototype.indexOf = function(elt) {
                for (var i = 0; i < this.length; i++) {
                    if (this[i] === elt) return i;
                }
                return -1;
            };
        }

        function getParentWidget(el) {
            var cur = el;
            while (cur && cur !== document.body) {
                if (cur.className && cur.className.indexOf('req-star-widget') !== -1) {
                    return cur;
                }
                cur = cur.parentNode;
            }
            return null;
        }

        var isPlaying = false;
        var audioEl = document.getElementById('fm-audio');
        var playBtn = document.getElementById('fm-play-btn');
        var historyItems = [];
        var lastTrackStr = "";

        function getStreamUrl() {
            var proto = (window.location.protocol === 'https:') ? 'https:' : 'http:';
            var url = <?= json_encode($streamUrl, JSON_HEX_TAG) ?>;
            return url.indexOf('//') === 0 ? proto + url : url;
        }

        function canPlayHtml5() {
            try {
                if (typeof Audio === "undefined") return false;
                var a = document.createElement('audio');
                return !!(a && (typeof a.play === 'function' || a.canPlayType));
            } catch(e) {
                return false;
            }
        }

        function toggleAudio() {
            if (!isPlaying) {
                playAudio();
            } else {
                pauseAudio();
            }
        }

        function showPlayerError(msg) {
            try {
                var box = document.getElementById('fm-player-error');
                if (!box) {
                    box = document.createElement('div');
                    box.id = 'fm-player-error';
                    box.style.cssText = 'margin:10px 0 0 0;font-size:12.5px;line-height:1.45;color:#ff8a80;text-align:center;';
                    var holder = document.getElementById('fm-controls-box');
                    var anchor = holder || document.getElementById('fm-title');
                    if (anchor && anchor.parentNode) {
                        anchor.parentNode.insertBefore(box, anchor.nextSibling);
                    }
                }
                box.innerHTML = msg;
            } catch (e) {}
        }

        function clearPlayerError() {
            try {
                var box = document.getElementById('fm-player-error');
                if (box && box.parentNode) box.parentNode.removeChild(box);
            } catch (e) {}
        }

        function playAudio() {
            try {
                if (!audioEl) audioEl = document.getElementById('fm-audio');
                if (audioEl && canPlayHtml5()) {
                    var stream = getStreamUrl();
                    audioEl.src = stream + (stream.indexOf('?') === -1 ? '?' : '&') + 'r=' + (new Date().getTime());
                    
                    try {
                        if (audioEl.load) audioEl.load();
                    } catch(e0) {}

                    clearPlayerError();
                    var playPromise = audioEl.play();
                    if (playPromise && typeof playPromise['catch'] === 'function') {
                        playPromise['catch'](function(err) {
                            isPlaying = false;
                            if (playBtn) playBtn.innerHTML = "Воспроизвести";
                            var name = (err && err.name) ? err.name : 'ошибка';
                            showPlayerError('Не удалось включить эфир (' + name + '). Проверьте громкость, вывод звука и поддержку MP3 в браузере. Прямая ссылка: ' + getStreamUrl());
                        });
                    }

                    isPlaying = true;
                    if (playBtn) playBtn.innerHTML = "Пауза";
                } else {
                    window.location.href = "/playlist.m3u";
                }
            } catch (e) {
                window.location.href = "/playlist.m3u";
            }
        }

        function pauseAudio() {
            try {
                if (audioEl && canPlayHtml5()) audioEl.pause();
                isPlaying = false;
                if (playBtn) playBtn.innerHTML = "Воспроизвести";
            } catch (e) {}
        }

        // Only attach audio events if HTML5 Audio is actually supported
        if (canPlayHtml5() && audioEl) {
            try {
                audioEl.onerror = function() {
                    isPlaying = false;
                    if (playBtn) playBtn.innerHTML = "Воспроизвести";
                    showPlayerError('Поток не открылся. Проверьте интернет и поддержку MP3 в браузере. Прямая ссылка: ' + getStreamUrl());
                };
                audioEl.onplay = function() { isPlaying = true; if (playBtn) playBtn.innerHTML = "Пауза"; clearPlayerError(); };
                audioEl.onpause = function() { isPlaying = false; if (playBtn) playBtn.innerHTML = "Воспроизвести"; };
                audioEl.onended = function() { isPlaying = false; if (playBtn) playBtn.innerHTML = "Воспроизвести"; };
            } catch(e) {}
        }

        function setVolume(val) {
            try {
                var volVal = document.getElementById('fm-vol-val');
                var volSlider = document.getElementById('fm-vol-slider');
                if (volVal) volVal.innerHTML = val + "%";
                if (volSlider && volSlider.value != val) volSlider.value = val;
                var floatVol = val / 100.0;
                if (canPlayHtml5() && audioEl) {
                    audioEl.volume = floatVol;
                }
                if (window.localStorage) localStorage.setItem('fm_vol', val);
            } catch(e) {}
        }

        function initVolume() {
            if (fmSystemVolumeOnly) return;
            try {
                if (window.localStorage) {
                    var savedVol = localStorage.getItem('fm_vol');
                    if (savedVol !== null && savedVol !== undefined) {
                        setVolume(parseInt(savedVol, 10));
                        return;
                    }
                }
            } catch(e) {}
            setVolume(100);
        }

        var lastMediaSessionMetadata = null;
        function updateMediaSession(data) {
            try {
                if (window.navigator && window.navigator.mediaSession && window.MediaMetadata && data && data.title) {
                    var artist = data.artist || '<?= FM_NAME ?>';
                    var album = (data.album && data.album !== 'Прямой Эфир') ? data.album : '<?= FM_NAME ?> — Прямой эфир';
                    var artwork = (data.cover && data.cover.indexOf('http') === 0) ? data.cover : window.location.protocol + '//' + window.location.host + (data.cover || '/icons/radio.gif');
                    if (lastMediaSessionMetadata && navigator.mediaSession.metadata &&
                        lastMediaSessionMetadata.title === data.title &&
                        lastMediaSessionMetadata.artist === artist &&
                        lastMediaSessionMetadata.album === album &&
                        lastMediaSessionMetadata.artwork === artwork) return;
                    navigator.mediaSession.metadata = new MediaMetadata({
                        title: data.title,
                        artist: artist,
                        album: album,
                        artwork: [
                            { src: artwork, sizes: '512x512', type: 'image/jpeg' }
                        ]
                    });
                    lastMediaSessionMetadata = {title: data.title, artist: artist, album: album, artwork: artwork};
                }
            } catch (e) {}
        }

        function initMediaSessionHandlers() {
            try {
                if (window.navigator && window.navigator.mediaSession && typeof window.navigator.mediaSession.setActionHandler === 'function') {
                    navigator.mediaSession.setActionHandler('play', function() { playAudio(); });
                    navigator.mediaSession.setActionHandler('pause', function() { pauseAudio(); });
                }
            } catch (e) {}
        }

        function initHistoryFromDOM() {
            try {
                var listEl = document.getElementById('fm-history-list');
                if (listEl) {
                    var lis = listEl.getElementsByTagName('li');
                    for (var i = 0; i < lis.length; i++) {
                        var text = lis[i].innerText || lis[i].textContent || '';
                        text = text.replace(/^[•\s]+/, '').replace(/^[\s\uFEFF\xA0]+|[\s\uFEFF\xA0]+$/g, '');
                        var alreadyHas = false;
                        for (var h = 0; h < historyItems.length; h++) {
                            if (historyItems[h] === text) { alreadyHas = true; break; }
                        }
                        if (text && !alreadyHas) {
                            historyItems.push(text);
                        }
                    }
                }
            } catch(e) {}
        }
        initHistoryFromDOM();

        function normTrack(str) {
            if (!str) return "";
            return String(str).toLowerCase()
                .replace(/\s*[\(\[](?:re-recorded|remastered|remaster|radio edit|original mix|bonus track|extended mix|album version|single version|feat\.?|ft\.?).*?[\)\]]/gi, '')
                .replace(/[^a-z0-9а-яё]/gi, '')
                .replace(/^[\s\uFEFF\xA0]+|[\s\uFEFF\xA0]+$/g, '');
        }

        function displayHistoryTrack(value) {
            var text = String(value || '');
            var parts = /^([\s\S]*?)\s+[—–-]\s+([\s\S]*)$/.exec(text);
            if (!parts) return text;
            var artist = parts[1].split(/[,;]/)[0].replace(/^\s+|\s+$/g, '');
            return artist + ' — ' + parts[2];
        }

        var lastHistoryMarkup = null;
        function renderHistory(serverHistoryArr, currentArtist, currentTitle) {
            var box = document.getElementById('fm-history-box');
            var list = document.getElementById('fm-history-list');
            if (!box || !list) return;

            var nowTrack = "";
            if (currentArtist && currentTitle && currentArtist !== '<?= FM_NAME ?>' && currentTitle.indexOf('Загрузка') === -1 && currentTitle.indexOf('Прямой Эфир') === -1) {
                nowTrack = currentArtist + ' — ' + currentTitle;
            }

            var normNow = normTrack(nowTrack);
            var newItems = [];
            var seen = {};
            if (normNow) seen[normNow] = true;

            // 1. Detect immediate local transition
            if (nowTrack && lastTrackStr && lastTrackStr !== nowTrack) {
                var normLast = normTrack(lastTrackStr);
                if (normLast && !seen[normLast]) {
                    newItems.push(lastTrackStr);
                    seen[normLast] = true;
                }
            }
            if (nowTrack) {
                lastTrackStr = nowTrack;
            }

            // 2. Incorporate server history items
            if (serverHistoryArr && serverHistoryArr.length > 0) {
                for (var i = 0; i < serverHistoryArr.length; i++) {
                    var s = (typeof serverHistoryArr[i] === 'object' && serverHistoryArr[i].track) ? serverHistoryArr[i].track : serverHistoryArr[i];
                    if (typeof s === 'string') {
                        s = s.replace(/\\"/g, '"').replace(/\\'/g, "'");
                        s = displayHistoryTrack(s);
                    }
                    if (!s) continue;
                    var normS = normTrack(s);
                    if (normS && !seen[normS]) {
                        newItems.push(s);
                        seen[normS] = true;
                    }
                }
            } else {
                for (var j = 0; j < historyItems.length; j++) {
                    var oldItem = historyItems[j];
                    var normOld = normTrack(oldItem);
                    if (normOld && !seen[normOld]) {
                        newItems.push(oldItem);
                        seen[normOld] = true;
                    }
                }
            }

            // 3. Keep up to 3 unique items
            historyItems = newItems.slice(0, 3);

            if (historyItems.length === 0) {
                box.style.display = 'none';
                return;
            }

            var html = '';
            for (var k = 0; k < historyItems.length; k++) {
                var borderStyle = (k < historyItems.length - 1) ? 'border-bottom: 1px dashed #222222;' : '';
                html += '<li style="padding: 2px 0; ' + borderStyle + '"><span style="color: #dedbd2; font-weight: bold; margin-right: 6px;">•</span> ' + escapeHtml(historyItems[k]) + '</li>';
            }
            if (html !== lastHistoryMarkup) {
                list.innerHTML = html;
                lastHistoryMarkup = html;
            }
            box.style.display = 'block';
        }

        function getXHR() {
            if (window.XMLHttpRequest) {
                return new XMLHttpRequest();
            }
            if (window.ActiveXObject) {
                try { return new ActiveXObject("Msxml2.XMLHTTP"); } catch (e1) {}
                try { return new ActiveXObject("Microsoft.XMLHTTP"); } catch (e2) {}
            }
            return null;
        }

        function escapeHtml(str) {
            if (!str) return '';
            return String(str)
                .replace(/&/g, '&amp;')
                .replace(/</g, '&lt;')
                .replace(/>/g, '&gt;')
                .replace(/"/g, '&quot;');
        }

        function updateTrackStatus() {
            var xhr = getXHR();
            if (!xhr) return;
            
            xhr.open("GET", "/api/status.php?r=" + Math.random(), true);
            xhr.onreadystatechange = function() {
                if (xhr.readyState === 4) {
                    if (xhr.status === 200) {
                        try {
                            var data;
                            if (window.JSON && window.JSON.parse) {
                                data = window.JSON.parse(xhr.responseText);
                            } else {
                                data = eval("(" + xhr.responseText + ")");
                            }
                            if (data && data.title) {
                                var titleEl = document.getElementById('fm-title');
                                var artistEl = document.getElementById('fm-artist');
                                var albumEl = document.getElementById('fm-album');
                                var coverEl = document.getElementById('fm-cover');

                                if (titleEl && titleEl.innerHTML !== escapeHtml(data.title)) titleEl.innerHTML = escapeHtml(data.title);
                                if (artistEl && artistEl.innerHTML !== escapeHtml(data.artist)) artistEl.innerHTML = escapeHtml(data.artist);
                                if (albumEl) {
                                    var alb = (data && data.album) ? data.album : "";
                                    var art = (data && data.artist) ? data.artist : "";
                                    if (alb && alb !== "Прямой Эфир" && alb.toLowerCase() !== art.toLowerCase() && alb.length > 0) {
                                        if (albumEl.innerHTML !== escapeHtml(alb)) albumEl.innerHTML = escapeHtml(alb);
                                        albumEl.style.display = "block";
                                    } else {
                                        albumEl.innerHTML = "";
                                        albumEl.style.display = "none";
                                    }
                                }
                                if (coverEl) {
                                    var newCover = (data && data.cover) ? data.cover : "/files/Cover.png";
                                    if (coverEl.getAttribute('src') !== newCover && coverEl.src.indexOf(newCover) === -1) {
                                        coverEl.src = newCover;
                                    }
                                    if (newCover.indexOf('Cover.png') !== -1 || newCover.indexOf('Logo.png') !== -1) {
                                        try { coverEl.style.objectFit = 'contain'; } catch(e){}
                                        coverEl.style.background = '#000';
                                    } else {
                                        try { coverEl.style.objectFit = 'cover'; } catch(e){}
                                    }
                                }

                                renderHistory(data.history, data.artist, data.title);
                                updateMediaSession(data);
                                if (data.request_id !== undefined) {
                                    renderNowPlayingStars(data.request_id, data.rating, data.votes, data.has_voted);
                                }
                            }
                        } catch (e) {}
                    }
                }
            };
            xhr.send(null);
        }

        var currentNowPlayingReqId = "<?php echo htmlspecialchars($initReqId, ENT_QUOTES, 'UTF-8'); ?>";
        var currentNowRating = <?php echo (float)$initRating; ?>;
        var currentNowVotes = <?php echo (int)$initVotes; ?>;
        var currentNowHasVoted = <?php echo $initHasVoted ? 'true' : 'false'; ?>;

        function setNowStarVisual(starSpan, isGold) {
            starSpan.className = isGold ? 'req-star gold' : 'req-star grey';
            var img = starSpan.getElementsByTagName('img')[0];
            if (!img) {
                starSpan.innerHTML = '<img width="14" height="14" class="req-star-img" alt="" style="vertical-align: middle; border: 0;">';
                img = starSpan.getElementsByTagName('img')[0];
            }
            var base = '/files/img/star_' + (isGold ? 'gold' : 'grey');
            if (img.getAttribute('srcset') !== base + '.svg?v=2 1x') img.setAttribute('srcset', base + '.svg?v=2 1x');
            if (img.getAttribute('src') !== base + '.gif?v=2') img.src = base + '.gif?v=2';
        }

        function hoverNowStars(val) {
            var widget = document.getElementById('fm-now-star-widget');
            if (!widget || widget.getAttribute('data-voted') === '1' || currentNowHasVoted) return;
            var spans = widget.getElementsByTagName('span');
            for (var i = 0; i < spans.length; i++) {
                if (spans[i].className && spans[i].className.indexOf('req-star') !== -1 && spans[i].className.indexOf('req-star-score') === -1) {
                    var sVal = parseInt(spans[i].getAttribute('data-val'), 10);
                    if (sVal) {
                        setNowStarVisual(spans[i], sVal <= val);
                    }
                }
            }
        }

        function resetNowStars() {
            var widget = document.getElementById('fm-now-star-widget');
            if (!widget) return;
            var rating = parseFloat(widget.getAttribute('data-rating')) || currentNowRating || 0;
            var votes = parseInt(widget.getAttribute('data-votes'), 10) || currentNowVotes || 0;
            var hasVoted = (widget.getAttribute('data-voted') === '1' || currentNowHasVoted);
            var activeStars = (votes > 0) ? Math.round(rating) : 0;

            var spans = widget.getElementsByTagName('span');
            for (var i = 0; i < spans.length; i++) {
                if (spans[i].className && spans[i].className.indexOf('req-star') !== -1 && spans[i].className.indexOf('req-star-score') === -1) {
                    var sVal = parseInt(spans[i].getAttribute('data-val'), 10);
                    if (sVal) {
                        setNowStarVisual(spans[i], votes > 0 && sVal <= activeStars);
                        spans[i].style.cursor = hasVoted ? 'default' : 'pointer';
                    }
                }
            }
        }

        function renderNowPlayingStars(reqId, rating, votes, hasVoted) {
            currentNowPlayingReqId = reqId || "";
            currentNowRating = parseFloat(rating) || 0;
            currentNowVotes = parseInt(votes, 10) || 0;
            currentNowHasVoted = !!hasVoted;

            var box = document.getElementById('fm-track-rating-box');
            if (!box) return;

            if (!currentNowPlayingReqId) {
                box.style.display = 'none';
                return;
            }
            box.style.display = 'block';

            var widget = document.getElementById('fm-now-star-widget');
            if (widget) {
                widget.setAttribute('data-request-id', currentNowPlayingReqId);
                widget.setAttribute('data-rating', currentNowRating);
                widget.setAttribute('data-votes', currentNowVotes);
                widget.setAttribute('data-voted', currentNowHasVoted ? '1' : '0');
                widget.className = 'req-star-widget' + (currentNowHasVoted ? ' req-voted' : '');
                var formattedRating = (Math.round(currentNowRating * 10) / 10).toFixed(1);
                var titleText = currentNowVotes > 0 
                    ? ('Оценка: ' + formattedRating + ' из 5 (голосов: ' + currentNowVotes + ')') 
                    : 'Нет оценок. Нажмите на звезду, чтобы оценить.';
                widget.setAttribute('title', titleText);

                var spans = widget.getElementsByTagName('span');
                var activeStars = (currentNowVotes > 0) ? Math.round(currentNowRating) : 0;
                for (var i = 0; i < spans.length; i++) {
                    if (spans[i].className && spans[i].className.indexOf('req-star') !== -1 && spans[i].className.indexOf('req-star-score') === -1) {
                        var sVal = parseInt(spans[i].getAttribute('data-val'), 10);
                        if (sVal) {
                            setNowStarVisual(spans[i], currentNowVotes > 0 && sVal <= activeStars);
                            if (currentNowHasVoted) {
                                spans[i].onclick = null;
                                spans[i].onmouseover = null;
                                spans[i].style.cursor = 'default';
                            } else {
                                (function(star, val) {
                                    star.onclick = function() { rateNowPlaying(star, val); };
                                    star.onmouseover = function() { hoverNowStars(val); };
                                    star.style.cursor = 'pointer';
                                })(spans[i], sVal);
                            }
                        }
                    }
                }
            }

            var scoreSpan = document.getElementById('fm-now-star-score');
            if (scoreSpan) {
                if (currentNowVotes > 0) {
                    var fVal = (Math.round(currentNowRating * 10) / 10).toFixed(1);
                    scoreSpan.innerHTML = '<strong class="score-val">' + fVal + '</strong> <span class="score-count">(' + currentNowVotes + ')</span>';
                } else {
                    scoreSpan.innerHTML = '<span class="score-none">нет оценок</span>';
                }
            }
        }

        function rateNowPlaying(starEl, val) {
            var ratingVal = parseInt(val, 10);
            if (!ratingVal || ratingVal < 1 || ratingVal > 5) return;

            var widget = (starEl ? getParentWidget(starEl) : null) || document.getElementById('fm-now-star-widget');
            if (!widget) return;
            if (widget.getAttribute('data-voted') === '1' || widget.className.indexOf('req-voted') !== -1 || currentNowHasVoted) return;

            var reqId = widget.getAttribute('data-request-id') || widget.getAttribute('data-id') || currentNowPlayingReqId;
            if (!reqId) return;

            var xhr = getXHR();
            if (!xhr) return;

            // Optimistically lock widget to prevent double click
            currentNowHasVoted = true;
            widget.setAttribute('data-voted', '1');
            if (widget.className.indexOf('req-voted') === -1) {
                widget.className += ' req-voted';
            }

            xhr.open("POST", "/api/requests.php?action=rate", true);
            xhr.setRequestHeader("Content-Type", "application/x-www-form-urlencoded");
            xhr.onreadystatechange = function() {
                if (xhr.readyState === 4 && xhr.status === 200) {
                    try {
                        var data = window.JSON && window.JSON.parse ? JSON.parse(xhr.responseText) : eval("(" + xhr.responseText + ")");
                        if (data && data.success) {
                            renderNowPlayingStars(reqId, data.rating, data.votes, true);
                        } else if (data && data.already_voted) {
                            renderNowPlayingStars(reqId, currentNowRating, currentNowVotes, true);
                        } else {
                            currentNowHasVoted = false;
                            widget.setAttribute('data-voted', '0');
                            widget.className = widget.className.replace(/\s*req-voted/g, '');
                            resetNowStars();
                        }
                    } catch(e) {
                        resetNowStars();
                    }
                }
            };
            xhr.send("request_id=" + encodeURIComponent(reqId) + "&rating=" + encodeURIComponent(ratingVal));
        }

        initVolume();
        initMediaSessionHandlers();
        updateTrackStatus();

        // Poll track status every 3 seconds
        setInterval(updateTrackStatus, 3000);
    </script>
</body>
</html>
