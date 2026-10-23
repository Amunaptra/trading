"""GET-only staged projection of actual ETH close; no canonical publication."""
import hashlib,importlib.util,json,sys,time
from pathlib import Path
from datetime import datetime,timezone
root=Path('/srv/ai-server/trading')
stage=root/'backups/successor_exact_close_stage_20261009T145418Z'
sys.path.insert(0,str(root/'execution_layer_v4/src'));sys.path.insert(0,str(root))
proof=json.loads((stage/'proof.json').read_text())
file=stage/'sync_closed_trades_once.py'
digest=hashlib.sha256(file.read_bytes()).hexdigest()
if not proof['passed'] or digest!=proof['staged_hashes']['execution_layer_v4/sync_closed_trades_once.py']:
    raise ValueError('stage_not_verified')
spec=importlib.util.spec_from_file_location('exact_close_replay',file)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
m.ROOT=root/'execution_layer_v4'
runtime=m.ROOT/'runtime';settings=m.read_json(m.ROOT/'config/settings.json',{})
settings['runtime_dir']=str(runtime)
target='ea23a4a9a206cda1b75392f20b6a21d016320d89ab3d65ff14a577309675e890'
intents=m.read_jsonl_tail(runtime/'order_intents.jsonl',300)
selected=[r for r in intents if m.plan_hash(r)==target]
if len(selected)!=1:raise ValueError('exact_intent_required')
reader=m.ClosedProjectionReader(m.BinanceClient(settings),time.monotonic()+40)
rows=m._project_closed_intents(settings,selected,{0:None},[0],time.monotonic()+40,reader,set(),True)
passed=(len(rows)==1 and rows[0]['plan_hash']==target and m.dec(rows[0]['qty'])==m.dec('.040')
    and m.dec(rows[0]['realized_pnl_usdt'])==m.dec('-.00520000')
    and m.dec(rows[0]['commission_usdt'])==m.dec('.07971760'))
result=dict(passed=passed,staging_backup=str(stage),source_hash=digest,exchange_gets=reader.calls,
    exchange_writes=0,canonical_writes=0,read_failures=reader.failures,
    rows=[{k:r.get(k) for k in ('plan_hash','symbol','qty','closed_at','realized_pnl_usdt','commission_usdt','net_pnl_usdt','outcome','exit_match_source')} for r in rows])
path=root/'research_lab/reports'/('successor_exact_close_replay_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
path.write_text(json.dumps(result,indent=2));print(json.dumps(dict(report=str(path),**result)))
raise SystemExit(not passed)
