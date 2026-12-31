<?php
require_once __DIR__.'/api/lib/station.php';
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
    <title>Клиенты — <?= FM_NAME ?></title>
    <link rel="shortcut icon" href="/icons/radio.gif?v=2" type="image/gif">
    <link rel="icon" href="/icons/radio.gif?v=2" type="image/gif">
    <meta http-equiv="X-UA-Compatible" content="IE=edge,chrome=1">
    <meta name="description" content="<?= fmEsc(FM_DESCRIPTION) ?>">
    <meta name="keywords" content="<?= FM_NAME ?>, radio, интернет радио">
    <link rel="stylesheet" type="text/css" href="/fonts/ubuntu.css?v=1">
    <link rel="stylesheet" type="text/css" href="/fonts/fira-sans-condensed.css?v=1">
    <link rel="stylesheet" type="text/css" href="/files/css/player.css?v=<?= filemtime(__DIR__.'/files/css/player.css') ?>">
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

                    <h1 class="fm-page-title">Клиенты <?= FM_NAME ?></h1>
                    <?php if (!is_file(dirname(__DIR__).'/app/faero/clients.php')): ?>
                    <a href="/playlist.m3u">M3U</a> · <a href="/playlist.pls">PLS</a><p><?= fmEsc(FM_STREAM) ?></p>
                    <?php else: include dirname(__DIR__).'/app/faero/clients.php'; endif; ?>
                </div>

                <?php include __DIR__ . '/footer.php'; ?>

            </div>
        </div>
    </div>

</body>
</html>
