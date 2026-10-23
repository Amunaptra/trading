"""Recover all frozen cohort price inputs by exact pointers, not a log rescan."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.capture_successor_short_cluster_sources import record


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_stage_output_required')
    raw=(STAGE/'successor_six_clock_controls_20261013_v1.json').read_bytes()
    pin=hashlib.sha256(raw).hexdigest()
    if pin!='f7f1302e1cd4862c1f99dc6875db7f925cf6f12258453362e42393f847a1b5ad':raise ValueError('original_cohort_pin')
    source=json.loads(raw)
    if source['missing_patterns'] or len(source['patterns'])!=3132:raise ValueError('whole_cohort_required')
    rows=[];total=0
    for item in source['patterns']:
        pointer=item['pointer'];path=Path(pointer['path']).resolve();size=pointer['bytes'];offset=pointer['offset']
        if (not path.is_relative_to(ROOT/'data_lake/cpc_successor/entry_v2_coverage')
                or type(size)is not int or not 0<size<=1000000 or type(offset)is not int or offset<0):
            raise ValueError('pointer_bound')
        total+=size
        if total>96*1024**2:raise ValueError('whole_read_bound')
        with path.open('rb') as stream:
            stream.seek(offset);line=stream.read(size)
        event,claimed=record(line)
        if (claimed!=pointer['record_sha256'] or event['symbol']!=item['symbol']
                or event['close_time']!=item['close_time'] or event['results']!=item['results']
                or event['membership_sha256']!=item['membership_sha256']):
            raise ValueError('frozen_pattern_identity')
        rows.append(dict(symbol=item['symbol'],close_time=item['close_time'],
            recorded_at_ms=event['recorded_at_ms'],evaluated_at_ms=event['evaluated_at_ms'],
            results=event['results'],archive=event.get('aggressor_flow_evidence'),pointer=pointer))
    archives=sum(r['archive'] is not None for r in rows)
    result=dict(schema_version='SuccessorSixClockAllPriceInputsV1',rows=rows,
        parent_sha256=pin,expected_pairs=3132,matched_pairs=len(rows),missing_pairs=[],
        archives_present=archives,archives_absent=3132-archives,pointer_reads=len(rows),bytes_read=total,
        full_log_rescan=False,within_clock_source_selection_used_outcome=False,
        clock_selection_retrospective=True,complete_new_entry_admission_evidence=False,
        financial_writes=0,exchange_requests=0,runtime_authority='NONE')
    with args.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))


if __name__=='__main__':main()
