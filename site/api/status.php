<?php
// Фасад: статус эфира + метаданные/обложки + рейтинг текущего трека.
require_once '/etc/fm.faero.top/secrets.php';
error_reporting(E_ALL & ~E_NOTICE & ~E_DEPRECATED & ~E_STRICT);
ini_set('display_errors', '0');
ini_set('log_errors', '1');
ini_set('error_log', '/var/log/php-sites/fm.faero.top.log');

require_once __DIR__ . '/config.php';

require_once __DIR__ . '/lib/common.php';
require_once __DIR__ . '/lib/metadata.php';
require_once __DIR__ . '/lib/requests.php';
require_once __DIR__ . '/lib/status.php';

// Прямой HTTP-запрос к /api/status.php
if (isset($_SERVER['SCRIPT_FILENAME']) && realpath($_SERVER['SCRIPT_FILENAME']) === realpath(__FILE__)) {
    header('Content-Type: application/json; charset=utf-8');
    header('Cache-Control: no-cache, must-revalidate');
    header('Access-Control-Allow-Origin: *');
    echo json_encode(get_fm_status(), JSON_UNESCAPED_UNICODE);
}
