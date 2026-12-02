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
        /* Square buttons */
        button,
        input[type="button"],
        input[type="submit"],
        input[type="reset"],
        .cta-btn,
        button.cta-btn,
        .y-btn-grad2 {
            -webkit-appearance: none !important;
            -moz-appearance: none !important;
            appearance: none !important;
            border-radius: 0 !important;
            -webkit-border-radius: 0 !important;
            -moz-border-radius: 0 !important;
        }

        .client-category {
            background: #111111;
            border: 1px solid #333333;
            padding: 16px 20px;
            margin-bottom: 20px;
            box-sizing: border-box;
        }
        .client-category-title {
            font-size: 17px;
            font-weight: bold;
            color: #fcc42e;
            margin-bottom: 8px;
            border-bottom: 1px solid #292929;
            padding-bottom: 6px;
        }
        .client-category-desc {
            font-size: 13px;
            color: #dedbd2;
            line-height: 1.6;
            margin-bottom: 12px;
        }
        .client-category-desc a,
        .client-category-desc a:visited {
            color: #dedbd2 !important;
            text-decoration: underline !important;
            transition: color 0.15s ease;
        }
        .client-category-desc a:hover {
            color: #fcc42e !important;
            text-decoration: underline !important;
        }
        .client-category-list {
            margin: 8px 0 14px 18px;
            padding: 0;
            color: #dedbd2;
            font-size: 13px;
            line-height: 1.6;
        }
        .client-category-list li {
            margin-bottom: 4px;
        }
        .url-box {
            background: #000000;
            border: 1px solid #d49f05;
            padding: 8px 12px;
            font-family: 'Consolas', 'Courier New', monospace !important;
            font-size: 13px;
            color: #fcc42e;
            word-break: break-all;
            margin: 8px 0 12px 0;
            display: block;
            width: 100%;
            box-sizing: border-box;
        }
        .action-row {
            margin-top: 10px;
        }
        .action-row a, .action-row button {
            display: inline-block;
            margin-right: 10px;
            margin-bottom: 6px;
            text-decoration: none;
        }
        .client-badge {
            display: inline-block;
            background: #222222;
            border: 1px solid #444444;
            color: #fcc42e;
            font-size: 11px;
            padding: 2px 8px;
            margin-left: 8px;
            vertical-align: middle;
            font-weight: normal;
        }
        .client-badge-dev {
            color: #ff9900;
            border-color: #774400;
        }
        .client-note {
            font-size: 12px;
            color: #888888;
            margin-top: 8px;
            line-height: 1.4;
        }

        /* Mobile adaptation (<= 768px) */
        @media screen and (max-width: 768px) {
            .client-category {
                padding: 12px 14px !important;
                margin-bottom: 14px !important;
            }
            .client-category-title {
                font-size: 15px !important;
                line-height: 1.35 !important;
                margin-bottom: 8px !important;
            }
            .client-badge {
                display: inline-block !important;
                margin-left: 0 !important;
                margin-top: 4px !important;
                font-size: 10.5px !important;
                padding: 1px 6px !important;
            }
            .client-category-desc {
                font-size: 12.5px !important;
                line-height: 1.5 !important;
                margin-bottom: 8px !important;
            }
            .client-category-list {
                margin: 6px 0 10px 16px !important;
                font-size: 12.5px !important;
                line-height: 1.5 !important;
            }
            .client-category-list li {
                margin-bottom: 4px !important;
            }
            .action-row {
                margin-top: 8px !important;
            }
            .action-row a, .action-row button {
                display: block !important;
                width: 100% !important;
                box-sizing: border-box !important;
                text-align: center !important;
                padding: 7px 10px !important;
                font-size: 12.5px !important;
                margin-right: 0 !important;
                white-space: normal !important;
                line-height: 1.35 !important;
            }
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

                    <!-- КАТЕГОРИЯ 1: КЛИЕНТ ПОД WINDOWS -->
                    <div class="client-category">
                        <div class="client-category-title">
                            Клиент FaeroFM под Windows
                            <span class="client-badge">Windows XP / Vista / etc.</span>
                        </div>
                        <div class="client-category-desc">
                            Официальное приложение для Windows, созданное <a href="//win7builds.t.me" target="_blank" rel="noopener noreferrer">Prgcadd</a> для быстрого и удобного прослушивания эфира прямо с рабочего стола без необходимости открывать браузер.
                        </div>
                        <ul class="client-category-list">
                            <li>Отображение названия трека, исполнителя и обложки альбома в реальном времени.</li>
                            <li>Встроенный каталог радиостанции с возможностью удобного заказа музыки прямо из приложения.</li>
                            <li>Потребляет минимум ресурсов компьютера, моментально запускается и автоматически проверяет наличие обновлений.</li>
                            <li>Полная совместимость как с классическими версиями, так и с современными окошками.</li>
                        </ul>
                        <div class="client-category-desc">
                           Временно не работает на старых версиях Windows, следите за обновлениями.
                        </div>
                        <div class="action-row">
                            <a href="http://lunastore.app/app.php?id=664" target="_blank" class="cta-btn y-btn-grad2" style="font-size: 13px; padding: 6px 18px !important;" rel="noopener noreferrer">
                                Скачать FaeroFM для Windows
                            </a>
                        </div>
                    </div>

                    <!-- КАТЕГОРИЯ 2: КЛИЕНТ ПОД WINDOWS PHONE -->
                    <div class="client-category">
                        <div class="client-category-title">
                            Клиент FaeroFM под Windows Phone
                            <span class="client-badge">Windows Phone 8 / Windows 10 Mobile</span>
                        </div>
                        <div class="client-category-desc">
                            Официальное мобильное приложение от <a href="//win7builds.t.me" target="_blank" rel="noopener noreferrer">Prgcadd</a>, разработанное специально для смартфонов на базе Windows Phone.
                        </div>
                        <ul class="client-category-list">
                            <li>Стабильное воспроизведение радиопотока в фоновом режиме.</li>
                            <li>Отображение обложек и информации о текущем треке в лаконичном стиле Metro.</li>
                            <li>Простая установка на совместимые устройства через установочный пакет приложения.</li>
                        </ul>
                        <div class="action-row">
                            <a href="//fm.faero.top/forclient/wp/lat.appx" target="_blank" download class="cta-btn y-btn-grad2" style="font-size: 13px; padding: 6px 18px !important;" rel="noopener noreferrer">
                                Скачать FaeroFM для Windows Phone (.appx)
                            </a>
                        </div>
                    </div>

                    <!-- КАТЕГОРИЯ 3: КЛИЕНТ ПОД ANDROID -->
                    <div class="client-category">
                        <div class="client-category-title">
                            Клиент FaeroFM под Android
                            <span class="client-badge">Android 4.0+</span>
                        </div>
                        <div class="client-category-desc">
                            Официальное приложение от <a href="//win7builds.t.me" target="_blank" rel="noopener noreferrer">Prgcadd</a> для смартфонов и планшетов на Android.
                        </div>
                        <ul class="client-category-list">
                            <li>Фоновое воспроизведение эфира с удобным управлением через системную шторку уведомлений.</li>
                            <li>Автоматическая загрузка обложек и отображение названия звучащей композиции на лету.</li>
                            <li>Быстрая и плавная работа без рекламы и фоновых перегрузок системы.</li>
                        </ul>
                        <div class="action-row">
                            <a href="//fm.faero.top/forclient/android/rel.apk" target="_blank" download class="cta-btn y-btn-grad2" style="font-size: 13px; padding: 6px 18px !important;" rel="noopener noreferrer">
                                Скачать FaeroFM для Android (.apk)
                            </a>
                        </div>
                    </div>

                    <!-- КЛИЕНТ ПОД IOS -->
                    <div class="client-category">
                        <div class="client-category-title">
                            Клиент FaeroFM под iOS
                            <span class="client-badge">iPhone 4S / iOS 6.1.3</span>
                        </div>
                        <div class="client-category-desc">
                            Нативное приложение для iOS 6 от <a href="https://tweedl3x.t.me" target="_blank" rel="noopener noreferrer">tweedl3x</a>.
                        </div>
                        <ul class="client-category-list">
                            <li>Радио, информация о треке, каталог, заказы и оценки.</li>
                            <li>Ранняя версия: установка проверена, работа потока и остальных функций ещё проверяется.</li>
                            <li>Исходный код и инструкция по сборке доступны на GitHub.</li>
                        </ul>
                        <div class="action-row">
                            <a href="https://github.com/tweedlexdev/FaeroFM-iOS6" target="_blank" class="cta-btn y-btn-grad2" style="font-size: 13px; padding: 6px 18px !important;" rel="noopener noreferrer">
                                FaeroFM для iOS на GitHub
                            </a>
                        </div>
                    </div>
                </div>

                <?php include __DIR__ . '/footer.php'; ?>

            </div>
        </div>
    </div>

</body>
</html>
