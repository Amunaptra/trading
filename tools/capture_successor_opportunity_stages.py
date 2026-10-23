"""Collect missing market/publication audit stages from pinned spans only.

Retains all six stage kinds in those spans for reuse, not a loss-only extract.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.capture_successor_short_cluster_sources import record,MAX_ROW

KINDS=('MARKET_JOB_QUEUED','MARKET_JOB_RESULT','MARKET_RESOURCE_DEFERRED',
       'SIGNAL_PLAN_DRAFT_REJECTED','SIGNAL_PLAN_PUBLICATION_FAILED','SIGNAL_PLAN_PUBLICATION')


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_stage_output')
    parent_raw=(STAGE/'successor_joint_original_sources_20261014_v1.json').read_bytes();parent=json.loads(parent_raw)
    if hashlib.sha256(parent_raw).hexdigest()!='6cdcecf9ab700f3f23d1069a6e354619c6f2e5325786c9dc0efc4121fe35ee4c':raise ValueError('frozen_parent')
    needles=[b'"kind":"'+k.encode()+b'"' for k in KINDS];rows=[];counts=Counter();retained=0;scanned=0
    for span in parent['scans']:
        path=Path(span['path']).resolve();limit=span['committed_bytes'];digest=hashlib.sha256();pos=0
        if not path.is_relative_to(ROOT/'data_lake/cpc_successor/entry_v2_coverage') or not 0<limit<=67108864:
            raise ValueError('pinned_span_scope')
        with path.open('rb') as stream:
            while pos<limit:
                offset=pos;line=stream.readline(min(MAX_ROW+1,limit-pos));pos+=len(line);digest.update(line)
                if not line.endswith(b'\n') or len(line)>MAX_ROW:raise ValueError('complete_committed_row')
                if not any(n in line for n in needles):continue
                event,claimed=record(line);retained+=len(line)
                if len(rows)>=20000 or retained>64*1024**2:raise ValueError('stage_capture_bound')
                rows.append(dict(event=event,pointer=dict(path=str(path),offset=offset,bytes=len(line),record_sha256=claimed)))
                counts[event['kind']]+=1
        if digest.hexdigest()!=span['scanned_sha256']:raise ValueError('original_span_changed')
        scanned+=limit;print(json.dumps(dict(segment=str(path),retained=len(rows))),flush=True)
    out=dict(rows=rows,kind_counts=dict(counts),scanned_bytes=scanned,retained_original_bytes=retained,
        parent_sha256=hashlib.sha256(parent_raw).hexdigest(),all_requested_stage_kinds_in_pinned_spans=True,
        full_chain_or_genesis_proof=False,exchange_requests=0,financial_writes=0,runtime_authority='NONE')
    with args.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k!='rows'}))


if __name__=='__main__':main()
