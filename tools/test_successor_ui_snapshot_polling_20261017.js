// Browser-free behavioral checks for the real snapshot request implementation.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('execution_layer_v4/ui/static/app.js', 'utf8');
const requestCode = source.slice(source.indexOf('let snapshotRequest = null;'), source.indexOf('async function closePosition'));
const refreshCode = source.slice(source.indexOf('let snapshotRefreshing = false;'), source.indexOf('["closedSearch"'));
async function main() {
  let calls = 0, timer, cleared = 0, release;
  let mode = 'pending';
  const context = vm.createContext({
    AbortController, Date,
    setTimeout(fn, ms) { assert.equal(ms, 8000); timer = fn; return 1; },
    clearTimeout() { cleared++; },
    fetch(url, options) {
      calls++;
      assert.equal(options.cache, 'no-store');
      if (mode === 'ok') return Promise.resolve({ok: true, json: async () => ({ok: true})});
      if (mode === 'http') return Promise.resolve({ok: false, status: 503});
      return new Promise((resolve, reject) => {
        release = resolve;
        options.signal.addEventListener('abort', () => reject(new Error('aborted')));
      });
    },
    render() {}, $() { return {}; }
  });
  vm.runInContext(requestCode + refreshCode, context);
  const a = context.getSnapshot(), b = context.getSnapshot();
  assert.equal(a, b); assert.equal(calls, 1);
  release({ok: true, json: async () => ({ok: true})});
  await a; assert.equal(cleared, 1);
  const aborted = context.getSnapshot(); timer();
  await assert.rejects(aborted, /aborted/);
  mode = 'http'; await assert.rejects(context.getSnapshot(), /snapshot 503/);
  mode = 'ok'; assert.equal((await context.getSnapshot()).ok, true);
  mode = 'pending'; const before = calls;
  const first = context.refresh(); await context.refresh();
  assert.equal(calls, before + 1);
  timer(); await first;
  mode = 'ok'; await context.refresh(); assert.equal(calls, before + 2);
  // Deadline covers body reads too, not only response headers.
  let bodyReady;
  const started = new Promise(resolve => { bodyReady = resolve; });
  context.fetch = async (url, options) => ({ok: true, json: () => new Promise((resolve, reject) => {
    options.signal.addEventListener('abort', () => reject(new Error('body aborted')));
    bodyReady();
  })});
  const body = context.getSnapshot(); await started; timer();
  await assert.rejects(body, /body aborted/);
  console.log('PASS: shared request, deadline, HTTP/abort recovery, refresh overlap, body deadline');
}
main().catch(error => { console.error(error); process.exitCode = 1; });
