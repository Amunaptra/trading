"""Positive bounded new AVA quote windows from existing journal, not a replay."""
import hashlib
import json
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading')
stage=Path('/tmp/successor_ava_stop_20261019')
capture=json.loads((stage/'capture.json').read_bytes())
row=capture['owners'][0];owner=row['owner'];cid=row['candidate']
assert cid=='bd9057088f2b565de733b0dca285b3236c8827b47cdfd70c9cd4fecdca000a68'
entry=owner['entry_order']['time']
trigger=next(o['response']['triggerTime'] for o in owner['exit_algo_observations']['observations'] if o['response'].get('actualOrderId'))
directory=ROOT/'data_lake/research/demo_price_evidence_v1'
paths=sorted(directory.glob('fc56b93a1814403aaaef5bfdd081be0f-*.jsonl'))
assert 0<len(paths)<=256
def stamp(r):return r.get('received_at_ms',r.get('observed_at_ms'))
headers=[];probed=0
for p in paths:
    size=p.stat().st_size
    assert size<=16*1024**2
    with p.open('rb') as f:
        head=f.readline(65537);probed+=len(head)
        f.seek(max(0,size-65536));tail=f.read(min(65536,size));probed+=len(tail)
    tail_lines=tail.splitlines(keepends=True)
    if size>65536:tail_lines=tail_lines[1:]
    tail_lines=[line for line in tail_lines if line.endswith(b'\n')]
    assert head.endswith(b'\n') and tail_lines
    first,last=stamp(json.loads(head)),stamp(json.loads(tail_lines[-1]))
    assert first is not None and last is not None
    headers.append(dict(path=str(p),bytes=size,first_ms=first,last_ms=last))
selected=[h for h in headers if any(h['first_ms']-60000<=t<=h['last_ms']+60000 for t in (entry,trigger))]
assert 0<len(selected)<=8
retained=[];scanned=0
for h in selected:
    p=Path(h['path'])
    with p.open('rb') as f:
        while f.tell()<h['bytes']:
            offset=f.tell();line=f.readline(min(65537,h['bytes']-offset))
            scanned+=len(line)
            assert scanned<=64*1024**2
            if not line.endswith(b'\n'):break
            r=json.loads(line)
            symbol=(r.get('event') or {}).get('s') if r['kind']=='received_demo_book' else r.get('symbol')
            if symbol!='AVAUSDT':continue
            at=stamp(r)
            radius=5000 if r['kind']=='received_demo_book' else 60000
            windows=[name for name,t in [('entry',entry),('stop_trigger',trigger)] if abs(at-t)<=radius]
            if windows:
                retained.append(dict(windows=windows,pointer=dict(path=str(p),offset=offset,bytes=len(line),sha256=hashlib.sha256(line).hexdigest()),record=r))
assert any(r['record']['kind']=='received_demo_book' and 'stop_trigger' in r['windows'] for r in retained)
out=dict(candidate=cid,entry_ms=entry,trigger_ms=trigger,endpoint_probed_bytes=probed,
         selected_segments=selected,scanned_bytes=scanned,observations=retained,
         no_absence_claim_from_locator=True,complete_mark_ticks=False,alternate_exit_replay=False,
         new_exchange_requests=0,production_changes=0)
with (stage/'demo_execution_windows_v1.json').open('x') as f:json.dump(out,f,indent=2,sort_keys=True)
print(json.dumps({'matches':len(retained),'scanned_bytes':scanned,'probe_bytes':probed,'segments':len(selected)}))
