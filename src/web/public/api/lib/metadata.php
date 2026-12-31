<?php
// Метаданные и обложки: iTunes, скачивание.
require_once __DIR__ . '/common.php';

// Reuse the existing static JPEG location. Only local, hash-named covers qualify.
function catalog_cover($url) {
    if (preg_match('~^/cache/covers/([a-f0-9]{32})\.jpg$~D', $url, $m)) {
        $source = dirname(__DIR__, 2) . $url;
        if (!is_file($source) || is_link($source)) return '/files/Cover.png';
        $small = thumbnail_path($source);
        if (is_file($small)) return '/cache/covers/' . basename($small);
        return '/api/requests.php?action=art&thumb=1&h=' . $m[1];
    }
    if (str_starts_with($url, '/api/requests.php?action=art&')) return $url . '&thumb=1';
    return '/files/Cover.png';
}

function thumbnail_path($source) {
    $key = md5('96:' . basename($source) . ':' . filemtime($source) . ':' . filesize($source));
    return dirname($source) . '/' . $key . '.jpg';
}

function serve_cover($source, $thumbnail) {
    $file = $source;
    if ($thumbnail && function_exists('imagecreatefromstring') && filesize($source) <= 8*1024*1024) {
        $small = thumbnail_path($source);
        if (!is_file($small)) {
            $size = @getimagesize($source);
            if ($size && max($size[0], $size[1]) > 96 && $size[0] * $size[1] <= 12000000 && min($size[0], $size[1]) > 0) {
                $image = @imagecreatefromstring(file_get_contents($source));
                if ($image) {
                    $edge = min($size[0], $size[1]);
                    $dst = imagecreatetruecolor(96, 96);
                    imagecopyresampled($dst, $image, 0, 0, intdiv($size[0]-$edge, 2),
                        intdiv($size[1]-$edge, 2), 96, 96, $edge, $edge);
                    $tmp = tempnam(dirname($small), '.thumb-');
                    if ($tmp !== false) {
                        if (!imagejpeg($dst, $tmp, 80) || !chmod($tmp, 0644) || !rename($tmp, $small)) {
                            @unlink($tmp);
                        }
                    }
                }
            }
        }
        if (is_file($small)) $file = $small;
    }
    header('Content-Type: image/jpeg');
    header('Cache-Control: public, max-age=604800');
    readfile($file);
    exit;
}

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
    $query = ($artist !== FM_NAME && !empty($artist)) ? ($artist . ' ' . $title) : $title;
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
