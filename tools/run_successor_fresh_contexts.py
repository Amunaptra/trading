"""Frozen six after212, existing verified reader; never a live admission path."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
from tools.read_successor_verified_prefix_tail import scan
from tools import extract_successor_remaining_entry_sources as extractor
STAGE=Path('/tmp/successor_impulse_origin_20261010');ROOT=Path('/mnt/SlotEng/Project/trading')


def main():
    def pinned(name,pin):
        raw=(STAGE/name).read_bytes()
        if len(raw)>32*1024**2 or hashlib.sha256(raw).hexdigest()!=pin:raise ValueError('pin:'+name)
        return json.loads(raw)
    current=pinned('successor_current_loss_delta_20261012T0248_v1.json','fbde61241747abfbc9d8746003b4004ff822a8abd303ed6d5a33c27359f90116')
    previous=pinned('successor_current_loss_delta_20261012T0105_v1.json','1404945707f8806c277edaec3b5746d9505750deab0d067d7443cf03b395988c')
    previous_ids={r['successor_candidate_id'] for r in previous['new_rows']}
    chosen=[dict(r,cohort='FRESH_SIX_AFTER212') for r in current['new_rows'] if r['successor_candidate_id'] not in previous_ids]
    if len(chosen)!=6 or len({r['successor_candidate_id'] for r in chosen})!=6:raise ValueError('six_membership')
    cohort=dict(rows=chosen,owners={r['successor_candidate_id']:current['new_owners'][r['successor_candidate_id']] for r in chosen},
        snapshot_sha256='fbde61241747abfbc9d8746003b4004ff822a8abd303ed6d5a33c27359f90116',runtime_authority='NONE')
    target=STAGE/'successor_fresh_six_cohort_20261012_v1.json'
    with target.open('x',encoding='utf-8') as out:json.dump(cohort,out,sort_keys=True,indent=2)
    cache=STAGE/'successor_native_geometry_ohlc_20261011_v1.json.gz';raw=cache.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='dd13f5913a6a11778bc1b6924ee5dd117ca8599034494f9add23e38e6b21842a':raise ValueError('cache_pin')
    with gzip.open(cache,'rb') as handle:decoded=handle.read(64*1024**2+1)
    if len(decoded)>64*1024**2:raise ValueError('cache_bound')
    prior=json.loads(decoded)['proof'];symbols={r['symbol'] for r in chosen}
    reader=Path(scan.__code__.co_filename)
    def actual_scan(root,start_day,visit):
        proof=scan(root,prior,start_day,visit,symbols,max_rollover_days=2)
        proof.update(actual_scanner_sha256=hashlib.sha256(reader.read_bytes()).hexdigest(),
            prior_cache_sha256='dd13f5913a6a11778bc1b6924ee5dd117ca8599034494f9add23e38e6b21842a')
        return proof
    extractor.scan=actual_scan
    sys.argv=['extract',str(ROOT),str(target),str(STAGE/'successor_fresh_six_contexts_20261012_v1.json'),'--expected-count','6']
    extractor.main()


if __name__=='__main__':main()
