<?php
ini_set('display_errors', '0');
error_reporting(E_ALL & ~E_NOTICE & ~E_DEPRECATED & ~E_STRICT);
ini_set('log_errors', '1');
ini_set('error_log', '/home/faero-fm/logs/php_errors.log');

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
    <title>Правообладателям — FaeroFM</title>
    <link rel="shortcut icon" href="/icons/radio.gif?v=2" type="image/gif">
    <link rel="icon" href="/icons/radio.gif?v=2" type="image/gif">
    <meta http-equiv="X-UA-Compatible" content="IE=edge,chrome=1">
    <meta name="description" content="FaeroFM — радио, которое вернёт тебя в лучшие времена. Здесь только старые хиты!">
    <meta name="keywords" content="FaeroFM, faero.top radio, радио faero, интернет радио 2000х, potok.faero.top, онлайн плеер, winamp radio">
    <link rel="stylesheet" type="text/css" href="/fonts/ubuntu.css?v=1">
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

                    <h1 class="fm-page-title">Правообладателям</h1>
                    <div class="fm-content-text">
                        <strong>FaeroFM</strong> является некоммерческим любительским интернет-радиопроектом, созданным энтузиастом исключительно в ознакомительных и ностальгических целях.
                    </div>
                    <div class="fm-content-text">
                        Проект не извлекает коммерческой выгоды, не взимает плату со слушателей и не занимается продажей, распространением или платным предоставлением доступа к аудиозаписям.
                    </div>

                    <div class="fm-section-title">Авторские права и материалы</div>
                    <ul class="fm-content-list">
                        <li>Все исключительные права на музыкальные произведения, фонограммы, тексты песен и товарные знаки принадлежат их законным правообладателям, авторам, исполнителям и звукозаписывающим компаниям.</li>
                        <li>Графические материалы (обложки альбомов) и текстовые метаданные треков подгружаются автоматически из открытых публичных информационных источников (Last.fm, Apple iTunes API) исключительно в целях идентификации играющей в эфире композиции.</li>
                    </ul>

                    <div class="fm-section-title">Порядок обращения правообладателей</div>
                    <div class="fm-content-text">
                        Если вы являетесь законным обладателем исключительных прав на какое-либо произведение, транслируемое в эфире радиостанции FaeroFM, и возражаете против его присутствия в ротации, мы незамедлительно снимем его с эфира по вашему обращению.
                    </div>
                    <div class="fm-content-text">
                        Для направления запроса об удалении композиции из ротации, пожалуйста, свяжитесь с нами по электронной почте: <strong><a href="mailto:support@faero.top" target="_blank" rel="noopener noreferrer">support@faero.top</a></strong>
                    </div>
                    <div class="fm-content-text">
                        Просим указать в письме:
                    </div>
                    <ul class="fm-content-list">
                        <li>Наименование и описание объекта авторского права или товарного знака;</li>
                        <li>Точный URL-адрес страницы на Faero.Top, содержащей спорные данные или ссылки;</li>
                        <li>Контактные данные заявителя (ФИО или наименование организации, email для обратной связи).</li>
                    </ul>
                </div>

                <?php include __DIR__ . '/footer.php'; ?>

            </div>
        </div>
    </div>
</body>
</html>
