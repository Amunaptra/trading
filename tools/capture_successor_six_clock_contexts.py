"""One pinned cold scan builds reusable original context/reference pointers."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.capture_successor_short_cluster_sources import record


def main():
    p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);args=p.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_stage_output')
    raw=(STAGE/'successor_six_clock_controls_20261013_v1.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!='f7f1302e1cd4862c1f99dc6875db7f925cf6f12258453362e42393f847a1b5ad':
        raise ValueError('frozen_parent_pin')
    parent=json.loads(raw);symbols=set(parent['observed_receipt_symbols'])
    first=((min(parent['clocks'])+1)//3600000)*3600000-1-3600000
    last=((max(parent['clocks'])+1)//3600000)*3600000-1
    hours=set(range(first,last+1,3600000));contexts=[];refs={};scanned=0
    for span in parent['spans']:
        path=Path(span['path']).resolve();limit=span['committed_bytes']
        if (not path.is_relative_to(ROOT/'data_lake/cpc_successor/entry_v2_coverage')
                or not 0<limit<=67108864 or scanned+limit>384*1024**2):raise ValueError('cold_span_bound')
        pos=0;digest=hashlib.sha256()
        with path.open('rb') as stream:
            while pos<limit:
                offset=pos;line=stream.readline(min(1000001,limit-pos));pos+=len(line);digest.update(line)
                if not line.endswith(b'\n') or len(line)>1000000:raise ValueError('committed_row_bound')
                context=b'"kind":"CONTEXT_FROZEN"' in line
                pattern=b'"kind":"PATTERN_EVALUATION"' in line
                if not context and not pattern:continue
                event,claimed=record(line)
                if event.get('symbol') not in symbols:continue
                pointer=dict(path=str(path),offset=offset,bytes=len(line),record_sha256=claimed)
                # Retain ALL visible context/reference pointers in these pinned
                # spans. Filtering to the six selected clocks discards prior
                # physical levels and forces another scan for later research.
                if context:
                    contexts.append(dict(event=event,pointer=pointer))
                elif pattern:
                    for side,result in event['results'].items():
                        if 'decision_time' not in result or 'frozen_breakout_level' not in result:continue
                        key=(event['symbol'],side,result['decision_time'])
                        if key not in refs:
                            refs[key]=dict(reference=result,recorded_at_ms=event['recorded_at_ms'],pointer=pointer)
                        elif refs[key]['reference']['frozen_breakout_level']!=result['frozen_breakout_level']:
                            raise ValueError('same_context_reference_price_conflict')
        if digest.hexdigest()!=span['current_scan_sha256']:raise ValueError('original_pinned_span_changed')
        scanned+=limit
        print(json.dumps(dict(segment=path.name,contexts=len(contexts),frozen_refs=len(refs))),flush=True)
    found={(r['event']['symbol'],r['event']['decision_time']) for r in contexts}
    required_found={(s,t) for s,t in found if t in hours}
    missing=[dict(symbol=s,decision=t) for s in sorted(symbols) for t in sorted(hours) if (s,t) not in found]
    out=dict(schema_version='SuccessorSixClockOriginalContextCaptureV1',contexts=contexts,
        frozen_reference_rows=[refs[k] for k in sorted(refs)],parent_sha256=hashlib.sha256(raw).hexdigest(),
        expected_context_pairs=len(symbols)*len(hours),context_pairs_found=len(required_found),missing_context_pairs=missing,
        all_captured_context_pairs=len(found),all_visible_contexts_indexed=True,
        duplicate_context_variants=len(contexts)-len(found),scanned_bytes=scanned,
        full_genesis_or_absence_proof=False,financial_writes=0,exchange_requests=0,runtime_authority='NONE')
    with args.output.open('x',encoding='utf-8') as stream:json.dump(out,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k not in ('contexts','frozen_reference_rows','missing_context_pairs')}))


if __name__=='__main__':main()
