"""Read-only, bounded canonical context-gap capture; no history substitution."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import time

sys.path.insert(0,'/srv/ai-server/trading')
from research_lab.alpha_program_v1.shared_public_store import SharedPublicStore
from research_lab.alpha_program_v1.cpc_feature_snapshot import _bars
from research_lab.cpc_successor_v1.causal_structure import MINIMUM_1H_BARS,HOUR_MS


def main():
    parser=argparse.ArgumentParser();parser.add_argument('output',type=Path);a=parser.parse_args()
    root=Path('/srv/ai-server/trading');path=root/'research_lab/runtime/entry_v2_coverage/status.json'
    if path.stat().st_size>16*1024**2:raise ValueError('status_bound')
    raw=path.read_bytes();status=json.loads(raw);symbols=status['missing_context_symbols']
    if not 1<=len(symbols)<=12 or len(set(symbols))!=len(symbols):raise ValueError('gap_scope_bound')
    at=int(time.time()*1000);decision=(at//HOUR_MS)*HOUR_MS-1;start=decision-(MINIMUM_1H_BARS-1)*HOUR_MS
    result=[]
    with SharedPublicStore(root,readonly=True) as store,store.snapshot_read():
        for symbol in symbols:
            selected=store.db.execute("SELECT payload FROM observations WHERE kind='klines' AND symbol=? "
                "AND event>=? AND event<=? AND json_extract(payload,'$.received_at_ms')<=? ORDER BY event,ref LIMIT 4097",
                (symbol,start,decision,at)).fetchall()
            if len(selected)>4096:raise ValueError('gap_record_bound:'+symbol)
            rows=[json.loads(r[0]) for r in selected];bars,conflicts=_bars(rows,symbol,decision,at)
            have={r['close_time'] for r in bars};expected=set(range(start,decision+1,HOUR_MS))
            missing=sorted(expected-have)
            stats=store.db.execute("SELECT count(*),count(DISTINCT event),min(event),max(event) "
                "FROM observations WHERE kind='klines' AND symbol=?",(symbol,)).fetchone()
            reason=('CONFLICTING_OR_INVALID_BARS' if conflicts else 'INSUFFICIENT_RETAINED_HISTORY' if
                bars and min(have)>start and have==set(range(min(have),decision+1,HOUR_MS)) else
                'NO_CANONICAL_HISTORY' if not bars else 'INTERNAL_OR_LATEST_GAPS')
            result.append(dict(symbol=symbol,reason=reason,raw_records=len(rows),canonical_bars=len(bars),
                required_bars=MINIMUM_1H_BARS,missing_count=len(missing),conflicts=conflicts,
                first_canonical_close=min(have) if have else None,last_canonical_close=max(have) if have else None,
                missing_intervals=_intervals(missing),cache_stats=dict(zip(('records','unique_closes','first','last'),stats)),
                raw_rows=rows))
    report=dict(captured_at_ms=at,decision_time=decision,expected_start=start,status_sha256=hashlib.sha256(raw).hexdigest(),
        status_generated_at_ms=status['generated_at_ms'],rows=result,
        reasons=dict(Counter(r['reason'] for r in result)),readonly_cache=True,sqlite_snapshot_transaction=True,
        request_count=0,financial_writes=0,listing_age_inferred=False,source_rule_changed=False)
    with a.output.open('x',encoding='utf-8') as out:json.dump(report,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k!='rows'}))
    print(json.dumps([{k:v for k,v in r.items() if k not in ('raw_rows','conflicts')} for r in result]))


def _intervals(times):
    intervals=[]
    for value in times:
        if intervals and value==intervals[-1]['last']+HOUR_MS:
            intervals[-1]['last']=value;intervals[-1]['bars']+=1
        else:intervals.append(dict(first=value,last=value,bars=1))
    return intervals


if __name__=='__main__':main()
