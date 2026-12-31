const assert = require('assert');
const vm = require('vm');
const source = require('fs').readFileSync(__dirname + '/../src/web/public/index.php', 'utf8');
const stars = [1,2,3,4,5].map(value => ({
  className: 'req-star grey', style: {}, getAttribute: () => value,
  getElementsByTagName: () => [{ className: 'req-star-img', getAttribute() {}, setAttribute() {} }]
}));
const widget = {
  style: {}, getElementsByTagName: () => stars,
  getAttribute(key) { return this[key]; },
  setAttribute(key, value) { this[key] = value; }
};
const ctx = vm.createContext({document: {getElementById: () => widget},
  currentNowPlayingReqId: '', pendingNowVote: '', hoveredNowStars: 0});
vm.runInContext(require('fs').readFileSync(__dirname + '/../src/web/public/files/js/ratings.js','utf8'), ctx);
vm.runInContext(source.slice(source.indexOf('function hoverNowStars'), source.indexOf('function rateNowPlaying')), ctx);
const gold = () => stars.filter(s => s.className === 'req-star gold').length;
ctx.renderNowPlayingStars('a', 1, 1, false);
ctx.hoverNowStars(4);
ctx.renderNowPlayingStars('a', 2, 2, false);
assert.strictEqual(gold(), 4);
ctx.resetNowStars();
assert.strictEqual(gold(), 2);
ctx.hoverNowStars(5);
ctx.renderNowPlayingStars('b', 0, 0, false);
assert.strictEqual(gold(), 0);
ctx.hoverNowStars(3);
ctx.renderNowPlayingStars('b', 1, 1, true);
assert.strictEqual(gold(), 1);
console.log('Star hover and refresh tests passed');
