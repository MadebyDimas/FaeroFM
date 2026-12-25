<?php

if (isset($_SERVER['SCRIPT_FILENAME']) && realpath($_SERVER['SCRIPT_FILENAME']) === realpath(__FILE__)) {
    http_response_code(403);
    exit('Access Denied');
}

$__secrets = '/etc/fm.faero.top/secrets.php';
if (is_file($__secrets)) { require_once $__secrets; }
