function getXHR() {
    if (window.XMLHttpRequest) {
        return new XMLHttpRequest();
    }
    if (window.ActiveXObject) {
        try { return new ActiveXObject("Msxml2.XMLHTTP"); } catch (e) {}
        try { return new ActiveXObject("Microsoft.XMLHTTP"); } catch (e) {}
    }
    return null;
}

function getParentWidget(el) {
    var cur = el;
    while (cur && cur !== document.body) {
        if (cur.className && cur.className.indexOf('req-star-widget') !== -1) {
            return cur;
        }
        cur = cur.parentNode;
    }
    return null;
}

function setStarVisual(starSpan, isGold) {
    var img = starSpan.getElementsByTagName('img')[0];
    var isSm = img ? img.className.indexOf('req-star-img-sm') !== -1 : starSpan.className.indexOf('req-star-sm') !== -1;
    starSpan.className = isGold ? 'req-star gold' : 'req-star grey';
    if (!img) {
        img = document.createElement('img');
        img.className = 'req-star-img' + (isSm ? ' req-star-img-sm' : '');
        img.width = isSm ? 11 : 14;
        img.height = isSm ? 11 : 14;
        img.alt = '';
        img.style.verticalAlign = 'middle';
        img.style.border = '0';
        starSpan.innerHTML = '';
        starSpan.appendChild(img);
    }
    var base = '/files/img/star_' + (isGold ? 'gold' : 'grey');
    var fallback = base + (isSm ? '_sm.gif?v=2' : '.gif?v=2');
    if (img.getAttribute('srcset') !== base + '.svg?v=2 1x') img.setAttribute('srcset', base + '.svg?v=2 1x');
    if (img.getAttribute('src') !== fallback) img.src = fallback;
}

// One tab stop per rating, arrow keys select a value without submitting it.
function setupStarKeys(widget) {
    if (!widget || !widget.querySelectorAll) return;
    var stars = widget.querySelectorAll('.req-star');
    var locked = widget.getAttribute('data-voted') === '1';
    function bind(star, i) {
        star.setAttribute('role', 'button');
        star.setAttribute('aria-label', 'Оценить на ' + (i + 1) + ' из 5');
        star.setAttribute('aria-disabled', locked ? 'true' : 'false');
        star.tabIndex = !locked && i === 0 ? 0 : -1;
        star.onfocus = function() {
            if (this.onmouseover) this.onmouseover();
        };
        star.onblur = function() {
            if (widget.getAttribute('data-voted') === '1') return;
            if (widget.id === 'fm-now-star-widget') resetNowStars();
            else resetWidgetStars(widget);
        };
        star.onkeydown = function(event) {
            event = event || window.event;
            if (widget.getAttribute('data-voted') === '1') return;
            var key = event.keyCode;
            if (key === 13 || key === 32) {
                if (!event.repeat) this.click();
            } else if (key >= 37 && key <= 40) {
                var next = Math.max(0, Math.min(4, i + (key === 37 || key === 40 ? -1 : 1)));
                stars[i].tabIndex = -1;
                stars[next].tabIndex = 0;
                stars[next].focus();
            } else return;
            return false;
        };
    }
    for (var i = 0; i < stars.length; i++) bind(stars[i], i);
}

if (document.querySelectorAll) {
    var ratingWidgets = document.querySelectorAll('.req-star-widget');
    for (var w = 0; w < ratingWidgets.length; w++) setupStarKeys(ratingWidgets[w]);
}
