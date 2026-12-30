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
    <link rel="stylesheet" type="text/css" href="/fonts/fira-sans-condensed.css?v=1">
    <link rel="stylesheet" type="text/css" href="/files/css/player.css?v=<?php echo time(); ?>">
    <link rel="stylesheet" type="text/css" href="/files/css/mobile.css?v=88">
    <style>
        button, input[type="button"], input[type="submit"], input[type="reset"], .cta-btn, button.cta-btn, .y-btn-grad2 {
            -webkit-appearance: none !important;
            -moz-appearance: none !important;
            appearance: none !important;
            border-radius: 0 !important;
            -webkit-border-radius: 0 !important;
            -moz-border-radius: 0 !important;
        }
        .client-row { display: flex; align-items: center; padding: 12px 0; }
        .client-row + .client-row { border-top: 1px solid #292929; }
        .client-row .fm-content-text { flex: 1; margin-bottom: 0; }
        .client-row .fm-section-title { margin: 0 0 4px; }
        .client-actions { width: 180px; text-align: center; }
        .client-actions .cta-btn {
            display: block; box-sizing: border-box; width: 100%;
            font-size: 13px; padding: 5px 16px !important; text-decoration: none;
        }
        .client-actions .client-proxy { display: inline-block; margin-top: 5px; font-size: 12px; color: #dedbd2 !important; }
        .client-actions .client-proxy:hover { color: #fcc42e !important; }
        @media (max-width: 640px) {
            .client-row { display: block; }
            .client-actions { width: 100%; margin-top: 10px; }
        }
    </style>
</head>

<body>
<?php include __DIR__ . '/header.php'; ?>

                <!-- CONTENT CARD -->
                <div class="fm-content-card">
                    <div style="margin-bottom: 18px;">
                        <a href="/" target="_self" onclick="window.close(); setTimeout(function(){ if (!window.closed) window.location.href='/'; }, 150); return false;" class="cta-btn y-btn-grad2" style="font-size: 13px; padding: 5px 16px !important; text-decoration: none;">
                            Вернуться к плееру
                        </a>
                    </div>

                    <h1 class="fm-page-title">Клиенты FaeroFM</h1>
                    <div class="client-list">
                        <div class="client-row">
                            <div class="fm-content-text">
                                <h2 class="fm-section-title">Windows</h2>
                                Windows XP и новее · Автор: <a href="//win7builds.t.me" target="_blank" rel="noopener noreferrer">Prgcadd</a>
                            </div>
                            <div class="client-actions">
                                <a class="cta-btn y-btn-grad2" href="//lunastore.app/app.php?id=664" target="_blank" rel="noopener noreferrer">.exe (LunaStore)</a>
                            </div>
                        </div>
                        <div class="client-row">
                            <div class="fm-content-text">
                                <h2 class="fm-section-title">Mac</h2>
                                macOS 10.6 и новее · Автор: <a href="//t.me/NeruBurningROM" target="_blank" rel="noopener noreferrer">NeruBurningROM</a>
                            </div>
                            <div class="client-actions">
                                <a class="cta-btn y-btn-grad2" href="https://dumpster.ralsei.tech/neru/FaeroFMForMac.dmg" target="_blank" rel="noopener noreferrer">.dmg</a>
                                <a class="client-proxy" href="/files/downloads/FaeroFMForMac.dmg">С прокси</a>
                            </div>
                        </div>
                        <div class="client-row">
                            <div class="fm-content-text">
                                <h2 class="fm-section-title">Android</h2>
                                Android 4.0 и новее · Автор: <a href="//win7builds.t.me" target="_blank" rel="noopener noreferrer">Prgcadd</a>
                            </div>
                            <div class="client-actions">
                                <a class="cta-btn y-btn-grad2" href="/clientss/rel.apk">.apk</a>
                            </div>
                        </div>
                        <div class="client-row">
                            <div class="fm-content-text">
                                <h2 class="fm-section-title">iOS</h2>
                                iOS 6 · Автор: <a href="//tweedl3x.t.me" target="_blank" rel="noopener noreferrer">Tweedlex</a>
                            </div>
                            <div class="client-actions">
                                <a class="cta-btn y-btn-grad2" href="//github.com/tweedlexdev/FaeroFM-iOS6" target="_blank" rel="noopener noreferrer">.ipa (GitHub)</a>
                            </div>
                        </div>
                        <div class="client-row">
                            <div class="fm-content-text">
                                <h2 class="fm-section-title">Windows Phone</h2>
                                Windows Phone 8 / Windows 10 Mobile · Автор: <a href="//win7builds.t.me" target="_blank" rel="noopener noreferrer">Prgcadd</a>
                            </div>
                            <div class="client-actions">
                                <a class="cta-btn y-btn-grad2" href="/clientss/lat.appx">.appx</a>
                            </div>
                        </div>
                        <div class="client-row">
                            <div class="fm-content-text">
                                <h2 class="fm-section-title">Cardputer Zero</h2>
                                Автор: <a href="https://t.me/advascriptcc" target="_blank" rel="noopener noreferrer">AdvaScriptCC</a>
                            </div>
                            <div class="client-actions">
                                <a class="cta-btn y-btn-grad2" href="https://cardputer.cc/#/apps/FAFM" target="_blank" rel="noopener noreferrer">CardputerZero Store</a>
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
