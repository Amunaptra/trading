"""Exact pointers only: recover all twelve owned sources from the frozen cohort."""
import argparse
import json
from pathlib import Path
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.capture_successor_short_cluster_sources import record,sha
from tools.capture_successor_eleven_sources import validate

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_staged_output')
    raw=(STAGE/'successor_six_clock_controls_20261013_v1.json').read_bytes()
    if sha(raw)!='f7f1302e1cd4862c1f99dc6875db7f925cf6f12258453362e42393f847a1b5ad':raise ValueError('cohort_pin')
    source=json.loads(raw);patterns={(r['symbol'],r['close_time']):r for r in source['patterns']}
    cash={r['successor_candidate_id']:r for r in source['canonical_cash']};rows=[];total=0
    if len(source['owners'])!=12 or len(cash)!=12:raise ValueError('whole_owned_population')
    for owner in source['owners']:
        cid=owner['candidate'];c=cash[cid];signal=owner['payload']['intent']['successor_signal_plan']
        pattern=patterns[(signal['symbol'],signal['close_time'])];pointer=pattern['pointer']
        path=Path(pointer['path']).resolve();offset=pointer['offset'];size=pointer['bytes']
        if not path.is_relative_to(ROOT/'data_lake/cpc_successor/entry_v2_coverage') or not 0<size<=1000000 or offset<0:
            raise ValueError('pointer_scope')
        with path.open('rb') as stream:stream.seek(offset);line=stream.read(size)
        event,claimed=record(line);total+=size
        if claimed!=pointer['record_sha256'] or event['symbol']!=signal['symbol'] or event['close_time']!=signal['close_time']:
            raise ValueError('exact_pointer_identity')
        if event['aggressor_flow_evidence']['price_evidence_id']!=signal['source_evidence_id']:raise ValueError('source_input_identity')
        rows.append(validate(event,claimed,pointer,dict(cash=c,signal=signal)))
    out=dict(expected=12,matched=12,missing=[],rows=sorted(rows,key=lambda r:r['cash']['opened_at']),
        parent_sha256=sha(raw),pointer_reads=12,bytes_read=total,complete_owned_population_in_frozen_clocks=True,
        clock_selection_used_closure_outcome=True,unowned_source_arms_not_measured=True,
        full_chain_verified=False,exchange_requests=0,financial_writes=0,runtime_authority='NONE')
    with args.output.open('x',encoding='utf-8') as handle:json.dump(out,handle,sort_keys=True,indent=2)
    print(json.dumps(dict(matched=12,pointer_reads=12,bytes_read=total)))

if __name__=='__main__':main()
