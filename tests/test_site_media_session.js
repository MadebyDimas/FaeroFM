const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const source = fs.readFileSync(path.join(__dirname, '../src/web/public/index.php'), 'utf8');
const start = source.indexOf('        var lastMediaSessionMetadata = null;');
const end = source.indexOf('        function initMediaSessionHandlers()', start);
assert(start >= 0 && end > start);

let creations = 0;
function MediaMetadata(value) { creations++; Object.assign(this, value); }
const navigator = {mediaSession: {}};
const window = {navigator, MediaMetadata, location: {protocol: 'https:', host: 'fm.example'}};
const ctx = vm.createContext({window, navigator, MediaMetadata});
vm.runInContext(source.slice(start, end), ctx);
const data = {title: 'Song', artist: 'Artist', album: 'Album', cover: '/cover.png'};
ctx.updateMediaSession(data);
ctx.updateMediaSession(data);
assert.strictEqual(creations, 1);
assert.strictEqual(navigator.mediaSession.metadata.artwork[0].src, 'https://fm.example/cover.png');
ctx.updateMediaSession({...data, cover: '/other.png'});
ctx.updateMediaSession({...data, title: 'Next'});
assert.strictEqual(creations, 3);
navigator.mediaSession.metadata = null;
ctx.updateMediaSession({...data, title: 'Next'});
assert.strictEqual(creations, 4);
console.log('Media Session tests passed');
