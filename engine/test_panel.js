const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const path = require('path');

const source = fs.readFileSync(path.join(__dirname, 'templates/panel.html'), 'utf8');

function extract(start, end) {
  const from = source.indexOf(start);
  const to = source.indexOf(end, from);
  assert(from >= 0 && to > from);
  return source.slice(from, to);
}

async function main() {
  const elements = {};
  const document = {
    getElementById(id) {
      if (!elements[id]) elements[id] = {};
      return elements[id];
    }
  };
  const ctx = vm.createContext({
    document,
    fetch: async () => ({ json: async () => ({ compressor_gain: 0, limiter_threshold: 0 }) })
  });
  vm.runInContext(extract('    async function loadSoundConfig()', '    async function saveSoundConfig()'), ctx);
  await ctx.loadSoundConfig();
  assert.strictEqual(elements['cfg-comp-gain'].value, 0);
  assert.strictEqual(elements['cfg-limiter'].value, 0);
  assert.strictEqual(elements['cfg-crossfade'].value, 3.5);

  const messages = [];
  let reloads = 0;
  const jingleCtx = vm.createContext({
    confirm: () => true,
    fetch: async () => ({ ok: true, json: async () => ({ success: false }) }),
    showSnackbar: message => messages.push(message),
    loadJingles: () => { reloads++; }
  });
  vm.runInContext(extract('    async function deleteJingle(id)', '    async function uploadJingle(e)'), jingleCtx);
  await jingleCtx.deleteJingle('test');
  assert.strictEqual(messages[0], 'Не удалось удалить джингл');
  assert.strictEqual(reloads, 0);

  const soundMessages = [];
  const soundCtx = vm.createContext({
    document: { getElementById: () => ({ value: '0' }) },
    fetch: async () => ({ json: async () => ({ success: false, error: 'Ошибка сохранения' }) }),
    showSnackbar: message => soundMessages.push(message)
  });
  vm.runInContext(extract('    async function saveSoundConfig()', '    // Logs'), soundCtx);
  await soundCtx.saveSoundConfig();
  assert.strictEqual(soundMessages[soundMessages.length - 1], 'Ошибка сохранения');
  console.log('Panel tests passed');
}

main().catch(error => { console.error(error); process.exitCode = 1; });
