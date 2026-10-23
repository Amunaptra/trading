"""Original pre-entry decision traces, using already-pinned committed spans."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.capture_successor_short_cluster_sources import record,sha,FIVE

def windows(analysis):
    chosen=[r for r in analysis['rows'] if r['symbol'] in ('RVNUSDT','MOVRUSDT','STXUSDT','NILUSDT')]
    if len(chosen)!=5 or any(r['origin']['status']!='OBSERVED_ACTIVE_LEG' for r in chosen):raise ValueError('declared_five_traces')
    return [dict(candidate=r['candidate'],symbol=r['symbol'],side=r['side'],outcome=r['outcome'],
        observed_price_leg_cross=r['origin']['leg']['first_cross'],original_source_close=r['source_close'],
        first=r['origin']['leg']['first_cross']-FIVE,last=r['source_close']) for r in chosen]

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_staged_output')
    raw=(STAGE/'successor_six_clock_controls_20261013_v1.json').read_bytes()
    if sha(raw)!='f7f1302e1cd4862c1f99dc6875db7f925cf6f12258453362e42393f847a1b5ad':raise ValueError('frozen_spans')
    parent=json.loads(raw);analysis_raw=(STAGE/'successor_twelve_source_analysis_20261013_v2.json').read_bytes()
    analysis=json.loads(analysis_raw);requests=windows(analysis)
    expected={(w['symbol'],t) for w in requests for t in range(w['first'],w['last']+1,FIVE)}
    found={};scanned=0;spans=[]
    for span in parent['spans']:
        path=Path(span['path']).resolve();limit=span['committed_bytes']
        if not path.is_relative_to(ROOT/'data_lake/cpc_successor/entry_v2_coverage') or not 0<limit<=67108864:
            raise ValueError('span_scope')
        if scanned+limit>384*1024**2:raise ValueError('byte_budget')
        pos=0;digest=hashlib.sha256()
        with path.open('rb') as stream:
            while pos<limit:
                offset=pos;line=stream.readline(min(1000001,limit-pos));pos+=len(line);digest.update(line)
                if not line.endswith(b'\n') or len(line)>1000000:raise ValueError('complete_row_bound')
                if b'"kind":"PATTERN_EVALUATION"' not in line or not any(
                    b'"symbol":"'+s.encode()+b'"' in line for s in ('RVNUSDT','MOVRUSDT','STXUSDT','NILUSDT')):continue
                event,claimed=record(line);key=(event['symbol'],event['close_time'])
                if key not in expected:continue
                if key in found:raise ValueError('duplicate_decision')
                found[key]=dict(event=event,record_sha256=claimed,
                    pointer=dict(path=str(path),offset=offset,bytes=len(line),record_sha256=claimed))
        if digest.hexdigest()!=span['current_scan_sha256']:raise ValueError('pinned_span_changed')
        scanned+=limit;spans.append(span)
        print(json.dumps(dict(segment=path.name,decisions=len(found))),flush=True)
    missing=[dict(symbol=s,close_time=t) for s,t in sorted(expected-set(found))]
    result=dict(requests=requests,expected=len(expected),matched=len(found),missing=missing,
        rows=[found[k] for k in sorted(found)],parent_sha256=sha(raw),analysis_sha256=sha(analysis_raw),
        scanned_bytes=scanned,spans=spans,committed_span_hashes_match=True,full_chain_verified=False,
        unknown_history_before_windows=True,clock_selection_retrospective=True,
        exchange_requests=0,financial_writes=0,runtime_authority='NONE',economic_validation=False)
    with args.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(dict(expected=len(expected),matched=len(found),missing=missing)))
    for key,item in sorted(found.items()):
        native=item['event']['results'].get('long',{})
        print(json.dumps(dict(symbol=key[0],utc=datetime.fromtimestamp(key[1]/1000,timezone.utc).isoformat(),
            status=native.get('status'),reasons=native.get('reason_codes'),decision=native.get('decision_time'),
            level=native.get('frozen_breakout_level'),first=native.get('first_breakout_close_time'),
            room=native.get('remaining_target_space_r'))))

if __name__=='__main__':main()
