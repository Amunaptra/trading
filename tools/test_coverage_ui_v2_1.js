// Isolated renderer QA: no network, timers, exchange calls, or browser required.
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const source = fs.readFileSync('execution_layer_v4/ui/static/app.js', 'utf8');
const code = source.slice(source.indexOf('const COVERAGE_LABELS'), source.indexOf('let successorRefreshing'));
const output = {};
const context = {successorExecutionView:null,renderDemoAuthority:()=>{},setText:(k,v)=>output[k]=v, setHtml:(k,v)=>output[k]=v,
  esc:v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;'),
  fmt:(v,n)=>Number(v).toFixed(n), fmtDate:v=>v||'-', age:v=>`${v}s`,
  card:(k,v)=>`${k}:${v};`, kv:v=>JSON.stringify(v),
  successorTime:v=>v==null?'-':new Date(v).toISOString(), successorNumber:v=>v==null?'-':String(v)};
vm.createContext(context);
vm.runInContext(code, context);
context.renderCoverage({health_state:'HEALTHY_SOURCE',source_available:true,updated_at:'now',
  symbol_count:32,context_ready_count:32,counters:{},pending:0,inflight:0,
  rows:[{symbol:'<script>',side:'long',status:'WAIT_BREAKOUT',reason_codes:[],close_time:1,stale:false}],
  market_rows:[{symbol:'TEST',side:'long',status:'ENTRY_MARKET_WINDOW_OBSERVED',reason_codes:[],
    close_time:1,window_fresh:false,same_latest_close:false}],diagnostics:[]});
assert.ok(output.successorCandidates.includes('&lt;script&gt;'));
assert.ok(!output.successorCandidates.includes('<script>'));
assert.ok(output.successorOutcomes.includes('GEÇMİŞ GÖZLEM — pencere kapalı'));
assert.ok(output.successorOutcomes.includes('önceki mum'));
assert.ok(output.successorOutcomes.includes('emir değil'));
assert.ok(output.successorOutcomes.includes('- / - / -'));
context.renderCoverage({source_available:true,counters:{},demo_execution:{available:true,
  state:'ACTIVE_DEMO',orders_enabled:true,generated_at_ms:Date.now(),
  recent_attempts:[{symbol:'COIN<script>',status:'REJECTED',reason:'demo_spread_above_existing_cap',
    preparation_trace:{stages:[{stage:'initial_facts_and_account',duration_ms:1420}],
      quote:{best_bid:'99',best_ask:'100',spread_bp:'100.5',spread_limit_bp:'20',
        transport:'DEMO_REST_FRESH_RECOVERY',age_ms:320}}}],
  demo_read_metrics:{requests:13,retries:1,deadline_exhausted:0}},diagnostics:[]});
assert.ok(output.successorAttempts.includes('COIN&lt;script&gt;'));
assert.ok(!output.successorAttempts.includes('COIN<script>'));
assert.ok(output.successorAttempts.includes('initial_facts_and_account: 1420 ms'));
assert.ok(output.successorAttempts.includes('100.50 bp / sınır 20 bp'));
assert.ok(output.successorAttempts.includes('DEMO_REST_FRESH_RECOVERY'));
assert.ok(output.successorSources.includes('tekrar 1'));
context.renderCoverage({health_state:'DEGRADED',source_available:false,updated_at:'now',diagnostics:['disconnected']});
assert.ok(!output.successorCandidates.includes('&lt;script&gt;'));
assert.ok(!output.successorOutcomes.includes('TEST'));
assert.ok(output.successorCards.includes('Değerlendirilen 5m coin olayları:-'));
assert.ok(output.successorDiagnostics.includes('disconnected'));
context.renderCoverage({source_available:true,full_universe:true,symbol_count:522,
  current_public_symbol_count:523,context_ready_count:500,demo_supported_symbol_count:480,
  demo_unsupported_symbol_count:42,counters:{signal_plans_added:4},source_snapshot_path:'status_ui.json',
  row_page:{offset:500,limit:50,total_symbols:522},rows:[{symbol:'P0521USDT',side:'long',
    status:'UNAVAILABLE',demo_compatibility:'UNSUPPORTED',eligibility_reason_codes:['demo_symbol_not_tradeable'],
    reason_codes:['context_warming_or_unavailable'],stale:true}],diagnostics:[]});
assert.ok(output.coveragePageStatus.includes('501–522 / 522'));
assert.ok(output.successorCandidates.includes('UNSUPPORTED'));
assert.ok(output.successorCandidates.includes('demo_symbol_not_tradeable'));
assert.ok(output.successorSources.includes('status_ui.json'));
assert.ok(output.successorCards.includes('522 / 523 / 500'));
assert.ok(source.includes('/api/cpc/coverage/overview'));
console.log('Coverage renderer: attempts/spread/recovery, escaping, expiry, no false zero, disconnect clear PASS');
