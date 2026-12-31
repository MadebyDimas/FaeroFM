const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const path = require('path');

const source = fs.readFileSync(path.join(__dirname, '../src/web/public/index.php'), 'utf8');
const start = source.indexOf('        function displayHistoryTrack(value)');
const end = source.indexOf('        function renderHistory(', start);
assert(start >= 0 && end > start);
const context = vm.createContext({});
vm.runInContext(source.slice(start, end), context);
assert.strictEqual(context.displayHistoryTrack('Время и Стекло, Олексій Потапенко — Дим - версия'),
                   'Время и Стекло — Дим - версия');
assert.strictEqual(context.displayHistoryTrack('AC/DC — Thunderstruck'), 'AC/DC — Thunderstruck');
assert.strictEqual(context.displayHistoryTrack('Без разделителя'), 'Без разделителя');
context.document = {};
vm.runInContext(fs.readFileSync(path.join(__dirname, '../src/web/public/files/js/ratings.js'), 'utf8'), context);
let src = '/files/img/star_gold.gif?v=2';
let writes = 0;
let srcset = '/files/img/star_gold.svg?v=2 1x';
let vectorWrites = 0;
const img = {
    className: 'req-star-img',
    getAttribute: name => name === 'srcset' ? srcset : src,
    setAttribute(name, value) {
        assert.strictEqual(name, 'srcset');
        srcset = value;
        vectorWrites++;
    },
    set src(value) { src = value; writes++; }
};
const star = { getElementsByTagName: () => [img], className: '' };
context.setStarVisual(star, true);
assert.strictEqual(writes, 0);
assert.strictEqual(vectorWrites, 0);
context.setStarVisual(star, false);
assert.strictEqual(writes, 1);
assert.strictEqual(vectorWrites, 1);
assert.strictEqual(src, '/files/img/star_grey.gif?v=2');
assert.strictEqual(srcset, '/files/img/star_grey.svg?v=2 1x');
img.className += ' req-star-img-sm';
context.setStarVisual(star, true);
assert.strictEqual(src, '/files/img/star_gold_sm.gif?v=2');
assert.strictEqual(srcset, '/files/img/star_gold.svg?v=2 1x');
console.log('Site history display tests passed');
