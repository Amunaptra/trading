"""One NEW TP cash mismatch window only; existing evidence, no exchange request."""
import hashlib
import json
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading')
PIN='07d0a4b8f3bbb6dface264198d6c25a077a07b5ee80826c99bd42576ae905a9e'
CID='1d8da37c3fa53c923f02eb809ebd7c2b999e19b6f8dfafc12aae00cba88eabae'
STAGE=Path('/tmp/successor_aria_tp_20261019T0923')
raw=Path('/tmp/successor_post_clock_epoch_20261017/heartbeat_20261019T0923_v1.json').read_bytes()
assert hashlib.sha256(raw).hexdigest()==PIN
capture=json.loads(raw)
item=next(r for r in capture['owners'] if r['candidate']==CID)
owner=item['owner']
trigger=next(r['response']['triggerTime'] for r in owner['exit_algo_observations']['observations']
             if str(r['response'].get('actualOrderId'))==str(owner['exit_order']['orderId']))
directory=ROOT/'data_lake/research/demo_price_evidence_v1'
paths=sorted(directory.glob('41d8bcc4b3e34d1b91584e6229738667-*.jsonl'))
assert 0<len(paths)<=256
def stamp(r):return r.get('received_at_ms',r.get('observed_at_ms'))
headers=[];probed=0
for path in paths:
    size=path.stat().st_size
    assert 0<size<=16*1024**2
    with path.open('rb') as f:
        head=f.readline(65537);probed+=len(head)
        f.seek(max(0,size-65536));tail=f.read(min(size,65536));probed+=len(tail)
    lines=tail.splitlines(keepends=True)
    if size>65536:lines=lines[1:]
    lines=[r for r in lines if r.endswith(b'\n')]
    assert head.endswith(b'\n') and lines
    first,last=stamp(json.loads(head)),stamp(json.loads(lines[-1]))
    assert first is not None and last is not None
    headers.append(dict(path=str(path),bytes=size,first_ms=first,last_ms=last))
selected=[r for r in headers if r['first_ms']-60000<=trigger<=r['last_ms']+60000]
assert 0<len(selected)<=4
observations=[];scanned=0
for segment in selected:
    with Path(segment['path']).open('rb') as f:
        while f.tell()<segment['bytes']:
            offset=f.tell();line=f.readline(min(65537,segment['bytes']-offset))
            scanned+=len(line);assert scanned<=64*1024**2
            if not line.endswith(b'\n'):break
            row=json.loads(line)
            symbol=(row.get('event') or {}).get('s') if row['kind']=='received_demo_book' else row.get('symbol')
            if symbol!='ARIAUSDT' or CID not in row.get('owner_candidates',[]):continue
            radius=5000 if row['kind']=='received_demo_book' else 60000
            if abs(stamp(row)-trigger)<=radius:
                observations.append(dict(pointer=dict(path=segment['path'],offset=offset,bytes=len(line),
                    sha256=hashlib.sha256(line).hexdigest()),record=row))
assert any(r['record']['kind']=='received_demo_book' for r in observations)
STAGE.mkdir(exist_ok=False)
output=dict(parent_sha256=PIN,candidate=CID,owner_record=item,trigger_ms=trigger,
    endpoint_probed_bytes=probed,selected_segments=selected,scanned_bytes=scanned,observations=observations,
    no_absence_claim_from_locator=True,complete_mark_ticks=False,alternate_exit_replay=False,
    new_exchange_requests=0,production_changes=0)
with (STAGE/'execution_window_v1.json').open('x') as f:json.dump(output,f,indent=2,sort_keys=True)
print(json.dumps(dict(matches=len(observations),scanned_bytes=scanned,probe_bytes=probed,segments=len(selected))))
