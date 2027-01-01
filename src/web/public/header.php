<?php
require_once __DIR__.'/api/lib/station.php';
// The original portal navigation is only used by its own installation.
$navigationUrl = $_SERVER['FM_NAVIGATION_URL'] ?? '';
if (!getenv('FM_STANDALONE') && $navigationUrl && FM_ID) {
    require_once __DIR__.'/api/lib/account.php';
    [, $fmIdentity] = fmProfile();
    $topbarNick = $fmIdentity['topbar_label'] ?? $fmIdentity['nick'] ?? null;
    $topbarAccountUrl = $fmIdentity ? FM_ID.'/account?from=fm' : '/account/login';
    $request = curl_init($navigationUrl);
    curl_setopt_array($request, [CURLOPT_RETURNTRANSFER => true, CURLOPT_TIMEOUT_MS => 350, CURLOPT_PROXY => '']);
    $bar = curl_exec($request);
    if (is_string($bar) && curl_getinfo($request, CURLINFO_RESPONSE_CODE) === 200) {
        echo strtr($bar, ['{{account_url}}' => fmEsc($topbarAccountUrl),
                          '{{account_label}}' => fmEsc($topbarNick ?: 'FaeroAccount')]);
    } else {
        echo '<a id="topbar-account" href="'.fmEsc($topbarAccountUrl).'">'.fmEsc($topbarNick ?: 'FaeroAccount').'</a>';
    }
?>
<script type="text/javascript">
(function () {
    var link = document.getElementById('topbar-account'), busy = false, last = 0;
    if (!link) return;
    var frame = document.createElement('iframe');
    frame.style.display = 'none';
    frame.title = 'FaeroAccount';
    document.body.appendChild(frame);
    function connect() {
        var now = new Date().getTime();
        if (now - last < 1500 || window.top !== window.self) return;
        last = now;
        frame.src = '/account/auto?t=' + now;
    }
    function refresh(connected) {
        if (busy) return;
        try {
            var req = window.XMLHttpRequest ? new XMLHttpRequest() : new ActiveXObject('Microsoft.XMLHTTP');
            req.open('GET', '/account/status?t=' + new Date().getTime(), true);
            req.onreadystatechange = function () {
                if (req.readyState !== 4) return;
                busy = false;
                if (req.status !== 200) return;
                var nick = req.responseText;
                link.href = nick ? '<?= fmEsc(FM_ID) ?>/account?from=fm' : '/account/login';
                while (link.firstChild) link.removeChild(link.firstChild);
                link.appendChild(document.createTextNode(nick || 'FaeroAccount'));
                if (!nick && connected !== true) connect();
            };
            busy = true;
            req.send(null);
        } catch (e) { busy = false; }
    }
    window.accountReady = function () { refresh(true); };
    if (link.href.indexOf('/account/login') !== -1) connect();
    if (window.addEventListener) {
        window.addEventListener('focus', refresh, false);
        document.addEventListener('visibilitychange', function () { if (!document.hidden) refresh(); }, false);
    }
    else if (window.attachEvent) window.attachEvent('onfocus', refresh);
}());
</script>
<?php } ?>
<?php if (getenv('FM_STANDALONE') && FM_ID): ?>
<?php require_once __DIR__.'/api/lib/account.php'; [, $identity] = fmProfile(); ?>
<a href="<?= $identity ? fmEsc(FM_ID) : '/account/login' ?>"><?= fmEsc($identity['nick'] ?? 'FaeroAccount') ?></a>
<?php endif; ?>
<?php if (is_file(__DIR__.'/files/theme.css')): ?><link rel="stylesheet" href="/files/theme.css"><?php endif; ?>
<style type="text/css">
.faero-tb-inner {
    width: 850px !important;
}
@media screen and (min-width: 1400px) {
    .faero-tb-inner {
        width: 980px !important;
    }
}
@media screen and (min-width: 1900px) {
    .faero-tb-inner {
        width: 1062px !important;
    }
}
</style>
    <div id="xouter">
        <div id="xcontainer">
            <div class="main-wrapper">

                <!-- TOP HEADER: LOGO -->
                <div id="top-header">
                    <div id="logo-box">
                        <?php if (is_file(__DIR__.'/files/station.png')): ?>
                        <img src="/files/station.png" alt="<?= FM_NAME ?>" style="max-width:100%;height:auto">
                        <?php elseif (FM_NAME !== 'FaeroFM'): ?>
                        <h1 style="text-align:center;padding:20px"><?= FM_NAME ?></h1>
                        <?php else: ?>
                        <img src="/files/img/logo-desktop.gif?v=<?= filemtime(__DIR__.'/files/img/logo-desktop.gif') ?>" alt="<?= FM_NAME ?>" class="fm-header-logo fm-logo-desktop" width="850" height="102" style="border: 0; display: block; margin: 0;">
                        <img src="/files/img/logo-mobile.gif?v=2" alt="<?= FM_NAME ?>" class="fm-header-logo fm-logo-mobile" width="1414" height="361" style="border: 0; display: none;">
                        <?php endif; ?>
                    </div>
                </div>

<script type="text/javascript">
<?php if (!getenv('FM_STANDALONE')): ?>
/* Пасхалка: десять нажатий на логотип. */
(function () {
    var logo = document.getElementById('logo-box');
    var clicks = 0;
    if (!logo) return;
    logo.onclick = function () {
        clicks++;
        if (clicks === 10) {
            clicks = 0;
            window.open('/files/perec-zastavka.mp4', '_blank');
        }
    };
})();

<?php endif; ?>
/* iOS 6 после поворота экрана не пересчитывает раскладку — заставляем вручную */
(function () {
    var meta = document.getElementsByName('viewport')[0];
    if (!meta) return;
    function reflow() {
        try {
            meta.setAttribute('content', 'width=device-width');
            var probe = document.createElement('div');
            probe.style.cssText = 'position:absolute;top:0;left:0;width:100%;height:0;';
            document.body.appendChild(probe);
            document.body.removeChild(probe);
            window.scrollTo(0, 0);
        } catch (e) {}
    }
    if (window.addEventListener) {
        window.addEventListener('orientationchange', function () { setTimeout(reflow, 350); }, false);
    }
})();
</script>
