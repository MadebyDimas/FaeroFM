<?php
require_once __DIR__.'/station.php';
// Общие утилиты: IP, JSON-файлы с блокировками, лог заявок.

function get_client_ip() {
    // nginx (real_ip) уже положил настоящий адрес клиента в REMOTE_ADDR.
    // Заголовки X-Forwarded-For / CF-Connecting-IP не доверяем: их подделывает клиент.
    $ip = isset($_SERVER['REMOTE_ADDR']) ? $_SERVER['REMOTE_ADDR'] : '';
    return filter_var($ip, FILTER_VALIDATE_IP) ? $ip : '0.0.0.0';
}

function fm_json_read($file) {
    if (!is_file($file)) return [];
    $fp = @fopen($file, 'rb');
    if (!$fp) return [];
    flock($fp, LOCK_SH);
    $raw = stream_get_contents($fp);
    flock($fp, LOCK_UN);
    fclose($fp);
    $data = json_decode((string)$raw, true);
    return is_array($data) ? $data : [];
}

function fm_json_write($file, $data) {
    $fp = @fopen($file, 'cb');
    if (!$fp) return false;
    $json = json_encode($data, JSON_UNESCAPED_UNICODE);
    if ($json === false) {
        flock($fp, LOCK_UN);
        fclose($fp);
        return false;
    }
    flock($fp, LOCK_EX);
    ftruncate($fp, 0);
    rewind($fp);
    $written = fwrite($fp, $json);
    fflush($fp);
    flock($fp, LOCK_UN);
    fclose($fp);
    return $written !== false;
}

// Атомарно добавляет заявку в общий лог (с блокировкой и лимитом размера).

function fm_append_request_log($entry, $maxEntries = 5000, $ttl = 2592000) {
    $logFile = dirname(__DIR__, 2) . '/cache/requests_log.json';
    $lockFile = dirname(__DIR__, 2) . '/cache/requests_log.lock';
    $lock = @fopen($lockFile, 'cb');
    if (!$lock) return false;
    flock($lock, LOCK_EX);
    $log = fm_json_read($logFile);
    $now = time();
    $filtered = [];
    foreach ($log as $item) {
        if (!empty($item['time']) && ($now - (int)$item['time'] < $ttl)) {
            $filtered[] = $item;
        }
    }
    $filtered[] = $entry;
    if (count($filtered) > $maxEntries) {
        $filtered = array_slice($filtered, -$maxEntries);
    }
    fm_json_write($logFile, $filtered);
    flock($lock, LOCK_UN);
    fclose($lock);
    return true;
}

function escape_liquidsoap_tag($val) {
    $val = trim((string)$val);
    $val = str_replace(["\r", "\n"], ' ', $val);
    $val = str_replace('\\', '\\\\', $val);
    $val = str_replace('"', '\"', $val);
    return $val;
}
