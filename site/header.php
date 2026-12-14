<?php
// FaeroFM Global Header (Includes Universal Topbar from faero.top + Logo Header)
$centralTopbar = '/var/www/faero.top/site/topbar.php';
if (file_exists($centralTopbar)) {
    require_once __DIR__.'/api/lib/account.php';
    [, $fmIdentity] = fmProfile();
    $topbarNick = $fmIdentity['nick'] ?? null;
    $topbarAccountUrl = $fmIdentity ? '//id.faero.top/?from=fm' : '/account/login';
    include $centralTopbar;
}
?>
<script type="text/javascript">
(function () {
    var link = document.getElementById('topbar-account'), busy = false;
    if (!link) return;
    function refresh() {
        if (busy) return;
        try {
            var req = window.XMLHttpRequest ? new XMLHttpRequest() : new ActiveXObject('Microsoft.XMLHTTP');
            req.open('GET', '/account/status?t=' + new Date().getTime(), true);
            req.onreadystatechange = function () {
                if (req.readyState !== 4) return;
                busy = false;
                if (req.status !== 200) return;
                var nick = req.responseText;
                link.href = nick ? '//id.faero.top/?from=fm' : '/account/login';
                while (link.firstChild) link.removeChild(link.firstChild);
                link.appendChild(document.createTextNode(nick || 'FaeroAccount'));
            };
            busy = true;
            req.send(null);
        } catch (e) { busy = false; }
    }
    if (window.addEventListener) window.addEventListener('focus', refresh, false);
    else if (window.attachEvent) window.attachEvent('onfocus', refresh);
}());
</script>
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
                        <img src="/files/img/logo-desktop.gif?v=<?php echo time(); ?>" alt="FaeroFM" class="fm-header-logo fm-logo-desktop" width="850" height="102" style="border: 0; display: block; margin: 0;">
                        <img src="/files/img/logo-mobile.gif?v=2" alt="FaeroFM" class="fm-header-logo fm-logo-mobile" width="1414" height="361" style="border: 0; display: none;">
                    </div>
                </div>

<script type="text/javascript">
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
