<?php
require_once __DIR__.'/api/lib/station.php';
if (!FM_SUGGEST_URL) { http_response_code(404); exit; }
ini_set('display_errors', '0');
error_reporting(E_ALL & ~E_NOTICE & ~E_DEPRECATED & ~E_STRICT);
ini_set('log_errors', '1');
ini_set('error_log', '/var/log/php-sites/fm.faero.top.log');
require_once __DIR__.'/api/lib/account.php';
[$accountStatus,$identity] = fmProfile();
$songCsrf = hash_hmac('sha256','song-suggestion',fmToken('Session'));
header('Cache-Control: no-cache, no-store, must-revalidate');
header('X-Content-Type-Options: nosniff');
header('X-Frame-Options: DENY');
header("Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-src 'self' ".(str_starts_with(FM_ID,"//") ? fmScheme().":".FM_ID : FM_ID)."; frame-ancestors 'none'; base-uri 'none'; form-action 'self'");
?>
<!DOCTYPE html>
<!--[if lt IE 7]><html class="ua-ie ua-ie6 lt-ie7" lang="ru"><![endif]-->
<!--[if IE 7]><html class="ua-ie ua-ie7" lang="ru"><![endif]-->
<!--[if IE 8]><html class="ua-ie ua-ie8" lang="ru"><![endif]-->
<!--[if (gte IE 9)|!(IE)]><!--><html lang="ru"><!--<![endif]-->
<head>
    <meta http-equiv="Content-Type" content="text/html; charset=utf-8">
    <meta http-equiv="X-UA-Compatible" content="IE=edge,chrome=1">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
    <title>Предложить песню — <?= FM_NAME ?></title>
    <link rel="shortcut icon" href="/icons/radio.gif?v=2" type="image/gif">
    <link rel="stylesheet" type="text/css" href="/fonts/ubuntu.css?v=1">
    <link rel="stylesheet" type="text/css" href="/fonts/fira-sans-condensed.css?v=1">
    <link rel="stylesheet" type="text/css" href="/files/css/player.css?v=<?= filemtime(__DIR__.'/files/css/player.css') ?>">
    <style type="text/css">
        html, body { height: 100%; background: #242424 !important; background-image: none !important; }
        .song-card { padding: 26px; color: #dedbd2; text-align: left; }
        .song-card .fm-page-title { margin: 0 0 18px; }
        .song-form { margin: 0; }
        .song-row { width: 100%; border-collapse: collapse; margin: 10px 0 14px; }
        .song-input-box { background: #000; border: 1px solid #d49f05; padding: 0 8px; }
        .song-button-cell { width: 1%; padding-left: 8px; white-space: nowrap; }
        .song-input { display: block; width: 100%; height: 32px; line-height: 32px; padding: 0; margin: 0; border: 0; outline: none; background: transparent; color: #fcc42e; font: 13px 'Fira Sans Condensed', 'Ubuntu', Arial, sans-serif; }
        .song-input:focus { color: #ffde40; }
        #song-submit { height: 34px; line-height: 32px !important; padding: 0 18px !important; box-sizing: border-box; }
        .song-result { margin-top: 12px; }
        @media screen and (max-width: 580px) { .song-card { padding: 18px; } }
    </style>
</head>
<body>
                <div class="song-card">
                    <h1 class="fm-page-title">Предложить песню</h1>
                    <?php if ($accountStatus === 503): ?>
                    <p class="fm-content-text">FaeroAccount временно недоступен. Попробуйте позже.</p>
                    <?php elseif (!$identity): ?>
                    <script type="text/javascript">
                    window.accountReady = function () { window.location.reload(); };
                    var lastSuggestionCheck = new Date().getTime();
                    function refreshSuggestionLogin() {
                        var frame = document.getElementById('suggest-login'), now = new Date().getTime();
                        if (!frame || document.hidden || now - lastSuggestionCheck < 1000) { return; }
                        lastSuggestionCheck = now;
                        frame.src = '/account/auto?t=' + now;
                    }
                    if (window.addEventListener) {
                        window.addEventListener('focus', refreshSuggestionLogin, false);
                        document.addEventListener('visibilitychange', refreshSuggestionLogin, false);
                    } else if (window.attachEvent) {
                        window.attachEvent('onfocus', refreshSuggestionLogin);
                    }
                    </script>
                    <iframe id="suggest-login" title="FaeroAccount" src="/account/auto" style="display:none"></iframe>
                    <p class="fm-content-text">Чтобы предложить песню, войдите в FaeroAccount.</p>
                    <a id="suggest-account-link" class="cta-btn y-btn-grad2" href="/account/login?next=suggest" target="_blank" rel="noopener">Войти через FaeroAccount</a>
                    <?php
                    $bar = dirname(__DIR__).'/app/shared/topbar.php';
                    if (is_readable($bar)) {
                        define('TOPBAR_LIBRARY', true);
                        require_once $bar;
                        if (function_exists('accountTab')) { accountTab('suggest-account-link','fm'); }
                    }
                    ?>
                    <?php else: ?>
                    <form id="song-form" class="song-form fm-content-text" method="post" action="/api/suggest.php">
                        <label for="song-name">Напишите название и исполнителя песни</label>
                        <input type="hidden" id="song-token" name="csrf" value="<?php echo htmlspecialchars($songCsrf, ENT_QUOTES, 'UTF-8'); ?>">
                        <table class="song-row" cellpadding="0" cellspacing="0" border="0"><tr>
                            <td><div class="song-input-box"><input type="text" id="song-name" class="song-input" name="song" maxlength="200" autocomplete="off"></div></td>
                            <td class="song-button-cell"><button type="submit" class="cta-btn y-btn-grad2" id="song-submit">Отправить</button></td>
                        </tr></table>
                        <div id="song-result" class="song-result" role="status"></div>
                    </form>
                    <?php endif; ?>
                </div>
<?php if ($identity): ?>
<script type="text/javascript">
(function () {
    var form = document.getElementById('song-form');
    var field = document.getElementById('song-name');
    var result = document.getElementById('song-result');
    var button = document.getElementById('song-submit');
    form.onsubmit = function () {
        var value = field.value.replace(/^\s+|\s+$/g, '');
        if (!value) { result.innerHTML = 'Напишите название и исполнителя.'; return false; }
        if (value.length > 200) { result.innerHTML = 'Не больше 200 символов.'; return false; }
        var xhr;
        try { xhr = new XMLHttpRequest(); } catch (e) {
            try { xhr = new ActiveXObject('Microsoft.XMLHTTP'); } catch (e2) {
                result.innerHTML = 'Не удалось отправить. Попробуйте другой браузер.'; return false;
            }
        }
        button.disabled = true;
        result.innerHTML = 'Отправка...';
        xhr.open('POST', '/api/suggest.php', true);
        xhr.setRequestHeader('Content-Type', 'application/x-www-form-urlencoded');
        xhr.onreadystatechange = function () {
            if (xhr.readyState !== 4) return;
            button.disabled = false;
            if (xhr.status === 200) {
                result.innerHTML = 'Спасибо! Предложение отправлено.';
                field.value = '';
            } else if (xhr.status === 401) {
                window.location.replace('/suggest');
            } else if (xhr.status === 429) {
                result.innerHTML = 'Можно предложить одну песню раз в 2 минуты. Попробуйте позже.';
            } else if (xhr.status === 403 && xhr.responseText.indexOf('"reason":"blocked"') !== -1) {
                result.innerHTML = 'Предложения песен с вашего адреса заблокированы.';
            } else if (xhr.status === 403) {
                result.innerHTML = 'Сессия устарела или запрос отклонён. Обновите страницу и попробуйте снова.';
            } else if (xhr.status === 503 || xhr.status === 0) {
                result.innerHTML = 'Не удалось подтвердить отправку. Возможно, предложение уже доставлено. Проверьте позже.';
            } else {
                result.innerHTML = 'Не удалось отправить предложение. Попробуйте позже.';
            }
        };
        xhr.send('csrf=' + encodeURIComponent(document.getElementById('song-token').value) + '&song=' + encodeURIComponent(value));
        return false;
    };
})();
</script>
<?php endif; ?>
</body>
</html>
