"""Bounded read-only source cache snapshot; reuse pinned compact/OI results."""
import hashlib
import json
from pathlib import Path
import sys
import time
sys.path.insert(0,'/srv/ai-server/trading')
import tools
BASE=Path('/tmp/successor_joint_participation_20261012')
tools.__path__=[str(BASE),*tools.__path__]
from tools.analyze_successor_joint_participation import identity,context_hour,join
from research_lab.alpha_program_v1.shared_public_store import SharedPublicStore
from research_lab.alpha_program_v1.cpc_feature_snapshot import _bars


def main():
    root=Path('/srv/ai-server/trading');source_raw=(BASE/'successor_selection_paths_20261011_v1.json').read_bytes()
    oi_path=root/'research_lab/reports/successor_positioning_controls_20261012_v1.json'
    if oi_path.stat().st_size>32*1024**2:raise ValueError('oi_file_bound')
    oi_raw=oi_path.read_bytes()
    pins=dict(source=hashlib.sha256(source_raw).hexdigest(),oi=hashlib.sha256(oi_raw).hexdigest())
    if pins!={'source':'86a8d873a849c6da7ee1562bb345b1c3a488b34217f84518cfe9885266150379',
              'oi':'44a610191795959e2ae37485be60f54b7562e1bc1a0f03fb3937ad636a5891ad'}:raise ValueError('input_pins')
    source,oi=json.loads(source_raw),json.loads(oi_raw)
    if len(source['rows'])!=2286:raise ValueError('original_scope')
    flows={};cache={};capture_time=int(time.time()*1000)
    with SharedPublicStore(root,readonly=True) as store,store.snapshot_read():
        for row in source['rows']:
            symbol=row['symbol'];hour=context_hour(row['close_time']);at=row['original_geometry']['as_of_ms']
            slot=(symbol,hour)
            if slot not in cache:
                records=store.db.execute("SELECT payload FROM observations WHERE kind='klines' AND symbol=? AND event=? ORDER BY ref LIMIT 65",slot).fetchall()
                if len(records)>64:raise ValueError('hourly_revision_bound')
                cache[slot]=[json.loads(r[0]) for r in records]
            raw_rows=cache[slot];bars,conflicts=_bars(raw_rows,symbol,hour,at)
            selected=None
            if len(bars)==1:
                matching=[r for r in raw_rows if r['source_ref']==bars[0]['source_ref']]
                if len(matching)!=1:raise ValueError('selected_receipt_identity')
                selected=matching[0]
            flows[identity(row)]=dict(selected=selected,conflicts=conflicts)
    result=join(source,oi,flows)
    result.update(source_hashes=pins,captured_at_ms=capture_time,sqlite_snapshot_readonly=True,
        queried_unique_hours=len(cache),raw_revision_records=sum(len(r) for r in cache.values()),
        scope=source['scope'],hourly_flow_role='ENTRY_ASOF_EXTRA_EVIDENCE_NOT_ORIGINAL_FROZEN_HOURLY_CUTOFF',
        implementation_sha256=hashlib.sha256((BASE/'analyze_successor_joint_participation.py').read_bytes()).hexdigest())
    target=BASE/'successor_joint_participation_20261012_v1.json'
    with target.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','scope')}))


if __name__=='__main__':main()
