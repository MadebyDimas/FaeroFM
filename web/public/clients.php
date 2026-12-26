<?php
ini_set('display_errors', '0');
error_reporting(E_ALL & ~E_NOTICE & ~E_DEPRECATED & ~E_STRICT);
ini_set('log_errors', '1');
ini_set('error_log', '/var/log/php-sites/fm.faero.top.log');

header("Cache-Control: no-cache, no-store, must-revalidate");
header("Pragma: no-cache");
header("Expires: 0");
?>
<!DOCTYPE html>
<!--[if lt IE 7]><html class="ua-ie ua-ie6 lt-ie7" lang="ru"><![endif]-->
<!--[if IE 7]><html class="ua-ie ua-ie7" lang="ru"><![endif]-->
<!--[if IE 8]><html class="ua-ie ua-ie8" lang="ru"><![endif]-->
<!--[if (gte IE 9)|!(IE)]><!--><html lang="ru"><!--<![endif]-->
<head>
    <meta http-equiv="Content-Type" content="text/html; charset=utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
    <title>Клиенты — FaeroFM</title>
    <link rel="shortcut icon" href="/icons/radio.gif?v=2" type="image/gif">
    <link rel="icon" href="/icons/radio.gif?v=2" type="image/gif">
    <meta http-equiv="X-UA-Compatible" content="IE=edge,chrome=1">
    <meta name="description" content="FaeroFM — радио, которое вернёт тебя в лучшие времена. Здесь только старые хиты!">
    <meta name="keywords" content="FaeroFM, faero.top radio, радио faero, интернет радио 2000х, potok.faero.top, онлайн плеер, winamp radio">
    <link rel="stylesheet" type="text/css" href="/fonts/ubuntu.css?v=1">
    <link rel="stylesheet" type="text/css" href="/files/css/player.css?v=<?php echo time(); ?>">
    <link rel="stylesheet" type="text/css" href="/files/css/mobile.css?v=88">
    <style>
        .client-back { display: inline-block; margin-bottom: 16px; color: #ccc !important; }
        .client-list { background: #111; border: 1px solid #303030; }
        .client-row { display: flex; align-items: center; padding: 16px 20px; color: #bbb; font-size: 13px; line-height: 1.5; }
        .client-row + .client-row { border-top: 1px solid #303030; }
        .client-row:hover { background: #181818; }
        .client-row svg { float: left; margin-right: 16px; color: #fcc42e; }
        .client-info { flex: 1; }
        .client-info h2 { margin: 0 0 3px; color: #fff; font-size: 18px; line-height: 1.3; }
        .client-info a, .client-alt { color: #ddd !important; text-decoration: underline; }
        .client-row a:hover, .client-back:hover { color: #fcc42e !important; }
        .client-actions { text-align: center; margin-left: 12px; }
        .client-actions .client-link {
            display: block; box-sizing: border-box; width: 164px; padding: 10px 6px;
            background: #fcc42e; color: #151000 !important; font-size: 14px; font-weight: bold; text-decoration: none !important;
        }
        .client-actions .client-link:hover { background: #ffda69; color: #000 !important; }
        .client-alt { display: block; margin-top: 6px; }
        @media (max-width: 640px) {
            .client-row { display: block; padding: 14px; }
            .client-row svg { margin-right: 10px; width: 30px; }
            .client-info { overflow: hidden; }
            .client-actions { margin: 12px 0 0; }
            .client-actions .client-link { width: 100%; padding: 12px 0; }
            .client-alt { padding: 5px 0; }
        }
    </style>
</head>

<body>
<?php include __DIR__ . '/header.php'; ?>

                <!-- CONTENT CARD -->
                <div class="fm-content-card">
                    <a class="client-back" href="/" onclick="window.close(); setTimeout(function(){ if (!window.closed) window.location.href='/'; }, 150); return false;">← Вернуться к плееру</a>
                    <h1 class="fm-page-title">Клиенты FaeroFM</h1>
                    <div class="client-list">
                        <div class="client-row">
                            <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M3 5l18-3v20L3 19z M11 4v16 M3 12h18"/></svg>
                            <div class="client-info">
                                <h2>Windows</h2>
                                Windows XP и новее · Автор: <a href="//win7builds.t.me" target="_blank" rel="noopener noreferrer">Prgcadd</a>
                            </div>
                            <div class="client-actions">
                                <a class="client-link" href="//lunastore.app/app.php?id=664" target="_blank" rel="noopener noreferrer">LunaStore ↗</a>
                            </div>
                        </div>
                        <div class="client-row">
                            <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M2 4h20v14H2z M2 14h20 M12 18v3 M8 21h8"/></svg>
                            <div class="client-info">
                                <h2>Mac</h2>
                                macOS 10.6 и новее · Автор: <a href="//t.me/NeruBurningROM" target="_blank" rel="noopener noreferrer">NeruBurningROM</a>
                            </div>
                            <div class="client-actions">
                                <a class="client-link" href="/files/downloads/FaeroFMForMac.dmg">Скачать с прокси</a>
                                <a class="client-alt" href="https://dumpster.ralsei.tech/neru/FaeroFMForMac.dmg" target="_blank" rel="noopener noreferrer">Прямая ссылка (DMG)</a>
                            </div>
                        </div>
                        <div class="client-row">
                            <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M4 11a8 8 0 0 1 16 0z M8 4L6 1 M16 4l2-3 M8 8h.1 M16 8h.1 M4 14v5h16v-5 M8 19v3 M16 19v3"/></svg>
                            <div class="client-info">
                                <h2>Android</h2>
                                Android 4.0 и новее · Автор: <a href="//win7builds.t.me" target="_blank" rel="noopener noreferrer">Prgcadd</a>
                            </div>
                            <div class="client-actions">
                                <a class="client-link" href="/clientss/rel.apk">Скачать APK</a>
                            </div>
                        </div>
                        <div class="client-row">
                            <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M7 2h10q2 0 2 2v16q0 2-2 2H7q-2 0-2-2V4q0-2 2-2z M10 5h4 M12 19h.1"/></svg>
                            <div class="client-info">
                                <h2>iOS</h2>
                                iOS 6 · Автор: <a href="//tweedl3x.t.me" target="_blank" rel="noopener noreferrer">Tweedlex</a>
                            </div>
                            <div class="client-actions">
                                <a class="client-link" href="//github.com/tweedlexdev/FaeroFM-iOS6" target="_blank" rel="noopener noreferrer">GitHub ↗</a>
                            </div>
                        </div>
                        <div class="client-row">
                            <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="M6 2h12v20H6z M9 7h6v6H9z M12 7v6 M9 10h6 M11 19h2"/></svg>
                            <div class="client-info">
                                <h2>Windows Phone</h2>
                                Windows Phone 8 / Windows 10 Mobile · Автор: <a href="//win7builds.t.me" target="_blank" rel="noopener noreferrer">Prgcadd</a>
                            </div>
                            <div class="client-actions">
                                <a class="client-link" href="/clientss/lat.appx">Скачать APPX</a>
                            </div>
                        </div>
                    </div>
                </div>

                <?php include __DIR__ . '/footer.php'; ?>

            </div>
        </div>
    </div>

</body>
</html>
