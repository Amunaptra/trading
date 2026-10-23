"""Bounded one-pass cold extraction of two exact owned management events."""
import hashlib
import json
from pathlib import Path

root=Path('/mnt/SlotEng/Project/trading')
capture=Path('/tmp/successor_post_clock_epoch_20261017/risk_exit_baseline_20261019_v1.json')
raw=capture.read_bytes()
assert hashlib.sha256(raw).hexdigest()=='3a4066fb8e1f1373ab6be77945a169d4b574c9345b4d35f260916ced9b757279'
owners=json.loads(raw)['owners']
identity={}
for row in owners:
    if (row['state']=='CLOSED' and row['canonical']['outcome']=='profit_lock'
            and row['owner']['entry_order']['time']>=1792337525306):
        for leg in row['owner'].get('protection_history',[]):
            client=leg.get('clientAlgoId','')
            if client.startswith('v4pl_'):
                identity[client]={'candidate':row['candidate'],'symbol':row['canonical']['symbol']}
assert len(identity)==2
path=root/'execution_layer_v4/runtime/profit_lock_events.jsonl'
assert path.stat().st_size<3*1024**2
events=[]
with path.open('rb') as handle:
    offset=0
    for line in handle:
        assert len(line)<65536
        if any(client.encode() in line for client in identity):
            event=json.loads(line)
            assert event['clientAlgoId'] in identity
            events.append(dict(offset=offset,line_sha256=hashlib.sha256(line).hexdigest(),
                               owner=identity[event['clientAlgoId']],event=event))
        offset+=len(line)
assert len(events)==2
pins={}
for rel in ['execution_layer_v4/src/successor_allocation_v2.py',
            'execution_layer_v4/successor_demo_consumer_v2.py',
            'execution_layer_v4/profit_lock_mirror_once.py',
            'execution_layer_v4/config/successor_demo_activation_v2.json']:
    pins[rel]=hashlib.sha256((root/rel).read_bytes()).hexdigest()
result=dict(capture_sha256=hashlib.sha256(raw).hexdigest(),source=str(path),
            scan_bytes=offset,events=events,live_source_pins=pins,
            no_exchange_requests=True,no_production_changes=True)
out=Path('/tmp/successor_risk_exit_branches_20261019_v1.json')
with out.open('x') as f: json.dump(result,f,indent=2,sort_keys=True)
print(json.dumps({'output':str(out),'matches':len(events),'scan_bytes':offset}))
