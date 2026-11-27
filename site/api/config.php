<?php

if (isset($_SERVER['SCRIPT_FILENAME']) && realpath($_SERVER['SCRIPT_FILENAME']) === realpath(__FILE__)) {
    http_response_code(403);
    exit('Access Denied');
}

$__secrets = '/home/faero-fm/secrets.php';
if (is_file($__secrets)) { require_once $__secrets; }
if (!defined('LASTFM_API_KEY')) {
    define('LASTFM_API_KEY', '');
}
