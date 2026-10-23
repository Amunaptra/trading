"""Recover original24bar stop inputs for ALL111entries by exact file pointers."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
import research_lab.cpc_successor_v1
research_lab.cpc_successor_v1.__path__=[str(STAGE/'research_lab/cpc_successor_v1'),*research_lab.cpc_successor_v1.__path__]
from tools.capture_successor_short_cluster_sources import record
from tools.replay_successor_six_clock_price_owners import decode


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True)
    p.add_argument('--cohort',choices=('original111','post_reload17','first_reload33'),default='original111');args=p.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_stage_output')
    name,pin={
        'original111':('successor_opportunity_cohort_20261014_v1.json','68f081a30964c9055b34266629f29aff341dc174f7e70020624981e5bc4ace40'),
        'post_reload17':('successor_post_reload_opportunity_cohort_20261015_v1.json','1124362202e4299ddb713acce23d92acefabea891c05efe971584b5e933f834b'),
        'first_reload33':('successor_first_reload_hour_cohort_20261015_v1.json','f3bcff8ff104fab0710029771b1a2b56838f2d4fe85ee494f509b4a8b6b44b81')
    }[args.cohort]
    raw=(STAGE/name).read_bytes();cohort=json.loads(raw)
    if hashlib.sha256(raw).hexdigest()!=pin:raise ValueError('frozen_cohort')
    rows=[];total=0
    for r in cohort['rows']:
        pointer=r['pattern_pointer'];path=Path(pointer['path']).resolve();size=pointer['bytes'];offset=pointer['offset']
        if not path.is_relative_to(ROOT/'data_lake/cpc_successor/entry_v2_coverage') or not 0<size<=1000000 or offset<0:raise ValueError('pointer_scope')
        with path.open('rb') as f:f.seek(offset);line=f.read(size)
        event,claimed=record(line);total+=len(line)
        if claimed!=pointer['record_sha256'] or event['results'][r['side']]!=r['native']:raise ValueError('original_native_identity')
        adapted=dict(archive=event['aggressor_flow_evidence'],evaluated_at_ms=event['evaluated_at_ms'],
            recorded_at_ms=event['recorded_at_ms'],symbol=r['symbol'],close_time=r['close_time'])
        at,receipts=decode(adapted)
        if any(b['received_at_ms']>r['native']['as_of_ms'] for b in receipts):raise ValueError('prefix_not_known_at_native_decision')
        rows.append(dict(candidate=r['candidate'],symbol=r['symbol'],side=r['side'],close_time=r['close_time'],
            original_archive_asof_ms=at,receipts=receipts,archive_raw_sha256=event['aggressor_flow_evidence']['raw_sha256'],pointer=pointer))
    out=dict(rows=rows,matched=len(rows),pointer_reads=len(rows),bytes_read=total,
        cohort_sha256=hashlib.sha256(raw).hexdigest(),raw_audit_rescanned=False,
        financial_writes=0,exchange_requests=0,runtime_authority='NONE')
    with args.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k!='rows'}))


if __name__=='__main__':main()
