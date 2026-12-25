const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const path = require('path');

const source = fs.readFileSync(path.join(__dirname, '../web/public/index.php'), 'utf8');
const start = source.indexOf('        function displayHistoryTrack(value)');
const end = source.indexOf('        function renderHistory(', start);
assert(start >= 0 && end > start);
const context = vm.createContext({});
vm.runInContext(source.slice(start, end), context);
assert.strictEqual(context.displayHistoryTrack('Время и Стекло, Олексій Потапенко — Дим - версия'),
                   'Время и Стекло — Дим - версия');
assert.strictEqual(context.displayHistoryTrack('AC/DC — Thunderstruck'), 'AC/DC — Thunderstruck');
assert.strictEqual(context.displayHistoryTrack('Без разделителя'), 'Без разделителя');
const starStart = source.indexOf('        function setNowStarVisual(');
const starEnd = source.indexOf('        function hoverNowStars(', starStart);
assert(starStart >= 0 && starEnd > starStart);
vm.runInContext(source.slice(starStart, starEnd), context);
let src = '/files/img/star_gold.gif';
let writes = 0;
const img = { getAttribute: () => src, set src(value) { src = value; writes++; } };
const star = { getElementsByTagName: () => [img], className: '' };
context.setNowStarVisual(star, true);
assert.strictEqual(writes, 0);
context.setNowStarVisual(star, false);
assert.strictEqual(writes, 1);
console.log('Site history display tests passed');
