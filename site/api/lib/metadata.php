<?php
// Метаданные и обложки: iTunes, скачивание.
require_once __DIR__ . '/common.php';

function primary_artist($artist) {
    $artist = trim((string)$artist);
    $parts = preg_split('/\s*[,;]\s*/u', $artist, 2);
    return trim($parts[0]) ?: $artist;
}

function display_history_track($track) {
    $parts = preg_split('/\s+(?:—|–|-)\s+/u', (string)$track, 2);
    return count($parts) === 2 ? primary_artist($parts[0]) . ' — ' . $parts[1] : (string)$track;
}

function download_image_to_file($url, $destFile) {
    if (empty($url) || !filter_var($url, FILTER_VALIDATE_URL)) {
        return false;
    }

    $tmpFile = $destFile . '.' . uniqid('tmp_', true);
    $fp = @fopen($tmpFile, 'wb');
    if (!$fp) {
        return false;
    }

    $ch = curl_init($url);
    $bytes = 0;
    curl_setopt($ch, CURLOPT_WRITEFUNCTION, function ($handle, $data) use ($fp, &$bytes) {
        $bytes += strlen($data);
        if ($bytes > 3 * 1024 * 1024) return 0;
        return fwrite($fp, $data);
    });
    curl_setopt($ch, CURLOPT_TIMEOUT, 4);
    curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 2);
    curl_setopt($ch, CURLOPT_FOLLOWLOCATION, true);
    curl_setopt($ch, CURLOPT_USERAGENT, "FaeroFM/2.0");
    $success = curl_exec($ch);
    $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);
    fclose($fp);

    if ($success && $httpCode === 200 && file_exists($tmpFile) && filesize($tmpFile) > 500
        && @exif_imagetype($tmpFile) === IMAGETYPE_JPEG) {
        if (@rename($tmpFile, $destFile)) {
            @chmod($destFile, 0644);
            return true;
        }
    }

    if (file_exists($tmpFile)) {
        @unlink($tmpFile);
    }
    return false;
}

/**
 * Fetch cover art and album information from iTunes.
 */
function fetch_itunes_fallback($artist, $title) {
    if (empty($title) || $title === 'Прямой Эфир' || $title === 'Загрузка эфира...') {
        return null;
    }

    $artist = primary_artist($artist);
    $query = ($artist !== 'FaeroFM' && !empty($artist)) ? ($artist . ' ' . $title) : $title;
    $searchQuery = urlencode(trim($query));
    $apiUrl = "https://itunes.apple.com/search?term={$searchQuery}&entity=song&limit=1";

    $ch = curl_init($apiUrl);
    curl_setopt($ch, CURLOPT_RETURNTRANSFER, true);
    curl_setopt($ch, CURLOPT_TIMEOUT, 3);
    curl_setopt($ch, CURLOPT_CONNECTTIMEOUT, 2);
    curl_setopt($ch, CURLOPT_USERAGENT, "FaeroFM/2.0");
    $json = curl_exec($ch);
    $httpCode = curl_getinfo($ch, CURLINFO_HTTP_CODE);
    curl_close($ch);

    if ($httpCode === 200 && !empty($json)) {
        $res = json_decode($json, true);
        if (!empty($res['results'][0]['artworkUrl100'])) {
            $item = $res['results'][0];
            return [
                'cover_url' => str_replace('100x100bb', '600x600bb', $item['artworkUrl100']),
                'album' => !empty($item['collectionName']) ? $item['collectionName'] : ''
            ];
        }
    }
    return null;
}
