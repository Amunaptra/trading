// No browser/network: execute the real authority renderer with a tiny DOM.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const source = fs.readFileSync('execution_layer_v4/ui/static/app.js', 'utf8');
const output = {}, pill = {};
const context = {document:{getElementById:()=>pill},setText:(k,v)=>output[k]=v};
vm.createContext(context);
vm.runInContext(source.slice(0,source.indexOf('const esc')),context);
const render = value => vm.runInContext(`successorExecutionView=${JSON.stringify(value)};renderDemoAuthority()`,context);
render({available:true,generated_at_ms:Date.now(),state:'ACTIVE_DEMO',orders_enabled:true});
assert.equal(output.submitPill,'DEMO EMİRLERİ AÇIK');
assert.ok(output.subtitle.includes('AÇIK'));assert.equal(pill.className,'pill ok');
render({available:true,generated_at_ms:Date.now(),state:'PAUSED',orders_enabled:false});
assert.equal(output.submitPill,'YENİ EMİR KAPALI');
render({available:true,generated_at_ms:Date.now()-21000,state:'ACTIVE_DEMO',orders_enabled:true});
assert.equal(output.submitPill,'EMİR DURUMU BELİRSİZ');
render({available:false});assert.equal(output.submitPill,'EMİR DURUMU BELİRSİZ');
console.log('Demo authority: active / paused / stale / missing PASS');
