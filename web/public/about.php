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
    <title>О проекте — FaeroFM</title>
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

                    <h1 class="fm-page-title">О радиостанции FaeroFM</h1>

                    <div class="fm-content-text">
                        <strong>FaeroFM</strong> — некоммерческое фанатское интернет-радио для тех, кто помнит или хочет впервые услышать музыку нулевых.
                        <div style="height: 5px; font-size: 0; line-height: 0;"></div>
                        Те самые песни из поездок с родителями на море, из Galaxy S3 друга, MP3-плеера сестры или радиоприёмника. Хиты, которые когда-то играли повсюду и которые хочется услышать снова.
                        <div style="height: 5px; font-size: 0; line-height: 0;"></div>
                        Мы собрали их в одном эфире — <strong>24/7, без регистрации, рекламы и прочего мусора.</strong>
                    </div>
                    <div class="fm-content-text">
                        FaeroFM работает не только в браузере. Подключайтесь через <strong>Winamp, AIMP, VLC, Windows Media Player и другие</strong> — просто откройте наш <a href="/playlist.m3u" target="_blank" download="FaeroFM.m3u" rel="noopener noreferrer">M3U</a> или <a href="/playlist.pls" target="_blank" download="FaeroFM.pls" rel="noopener noreferrer">PLS</a> плейлист или <a href="<?= htmlspecialchars(getenv('FM_STREAM_URL') ?: '//potok.faero.top', ENT_QUOTES, 'UTF-8') ?>" target="_blank" rel="noopener noreferrer">MP3</a>.
                        <div style="height: 5px; font-size: 0; line-height: 0;"></div>
                        Сайт станции вроде бы похож на те самые старые станции — простые, ламповые. Он работает даже на <strong>Internet Explorer 6</strong>, что ж тут говорить.
                    </div>
                    <div class="fm-content-text">
                        Есть любимый трек? Делитесь им, общайтесь с другими слушателями и просто заглядывайте к нам в <strong><a href="//faerochat.t.me" target="_blank" rel="noopener noreferrer">Telegram-чат</a></strong>.
                        <div style="height: 5px; font-size: 0; line-height: 0;"></div>
                        FaeroFM — один из проектов <strong><a href="//faero.top" target="_blank" rel="noopener noreferrer">Faero.Top</a></strong> — портала, который пытается сохранить атмосферу классического веба и сделать её снова пригодной для повседневного использования.
                        <div style="height: 5px; font-size: 0; line-height: 0;"></div>
                        Также исходный код проекта есть на <strong><a href="//github.com/MadebyDimas/FaeroFM" target="_blank" rel="noopener noreferrer">GitHub</a></strong>.
                    </div>
                </div>

                <?php include __DIR__ . '/footer.php'; ?>

            </div>
        </div>
    </div>
</body>
</html>
