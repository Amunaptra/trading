"""As-of quantity/value decomposition from target locators; no trade outcomes."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
import math
from pathlib import Path
import sqlite3

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/liquidation_forward_readiness_20261016')
HOUR=3600000


def decompose(previous_quantity,quantity,previous_value,value):
    if any(not math.isfinite(v) or v<=0 for v in [previous_quantity,quantity,previous_value,value]):raise ValueError('positive_finite_oi_pair')
    q=quantity/previous_quantity-1;v=value/previous_value-1
    factor=(value/quantity)/(previous_value/previous_quantity)-1
    if not math.isclose(1+v,(1+q)*(1+factor),rel_tol=1e-12,abs_tol=1e-12):raise ValueError('multiplicative_identity')
    return dict(quantity_change=q,value_change=v,implied_valuation_factor_change=factor,
         value_down_without_quantity_down=v<0 and q>=0,quantity_down_without_value_down=q<0 and v>=0)


def semantic_profile(rows,decisions):
    ordered=sorted(rows,key=lambda r:(r[1],r[0]));known={};latest=None;index=0;counts=Counter();examples=[]
    for at in decisions:
        counts['decisions']+=1
        while index<len(ordered) and ordered[index][1]<=at:
            event,receipt,quantity,value=ordered[index]
            if event<=at:
                known[event]=(quantity,value);latest=event if latest is None else max(latest,event)
            index+=1
        if latest is None or latest-HOUR not in known:counts['missing_exact_known_pair']+=1;continue
        if at-latest>1800000:counts['pair_older_than30m']+=1;continue
        q,v=known[latest];pq,pv=known[latest-HOUR]
        try:result=decompose(pq,q,pv,v)
        except ValueError:counts['invalid_nonpositive_pair']+=1;continue
        counts['measured_pairs']+=1
        counts['value_down']+=result['value_change']<0;counts['quantity_down']+=result['quantity_change']<0
        for key in ['value_down_without_quantity_down','quantity_down_without_value_down']:
            counts[key]+=result[key]
        if (result['value_down_without_quantity_down'] or result['quantity_down_without_value_down']) and len(examples)<5:
            examples.append(dict(decision_utc=datetime.fromtimestamp(at/1000,timezone.utc).isoformat(),oi_period_end_ms=latest,**result))
    return dict(counts=counts,first_examples=examples)


def main():
    parser=argparse.ArgumentParser()
    for key in ['database','index-summary','coverage-readiness','output']:parser.add_argument('--'+key,type=Path,required=True)
    args=parser.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_cold_output')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    summary=json.loads(args.index_summary.read_bytes());coverage=json.loads(args.coverage_readiness.read_bytes())
    if sha(args.database)!=summary['database_sha256'] or sha(args.coverage_readiness)!=summary['coverage_readiness_sha256']:raise ValueError('input_identity')
    db=sqlite3.connect(args.database.as_uri()+'?mode=ro',uri=True)
    rows={s:[] for s in ['BTCUSDT','ETHUSDT']};bytes_read=0;invalid_quantity=0
    for name in [r[0] for r in db.execute('SELECT path FROM files ORDER BY path')]:
        path=ROOT/name
        with path.open('rb') as stream:
            for offset,length,symbol,event,receipt,expected in db.execute('SELECT byte_offset,byte_length,symbol,period_end_ms,received_at_ms,record_sha256 FROM locators WHERE path=? AND valid=1 ORDER BY byte_offset',(name,)):
                stream.seek(offset);raw=stream.read(length);bytes_read+=length;record=json.loads(raw)
                body={k:v for k,v in record.items() if k!='record_sha256'}
                if record['record_sha256']!=expected or hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()!=expected:raise ValueError('target_pointer_identity')
                quantity=float(record['sum_open_interest']);value=float(record['sum_open_interest_value'])
                if not math.isfinite(quantity) or quantity<=0:invalid_quantity+=1;continue
                rows[symbol].append((event,receipt,quantity,value))
    db.close();decisions=[]
    for day in coverage['days']:
        start=int(datetime.fromisoformat(day['date_utc']+'T00:00:00+00:00').timestamp()*1000)
        decisions.extend(range(start+900000,start+86400001,900000))
    profiles={symbol:dict(all_calendar=semantic_profile(data,decisions),
        first30_calendar_days=semantic_profile(data,decisions[:30*96]),
        subsequent_calendar_days=semantic_profile(data,decisions[30*96:])) for symbol,data in rows.items()}
    out=dict(captured_at=datetime.now(timezone.utc).isoformat(),profiles=profiles,
        invalid_quantity_records=invalid_quantity,body_bytes_read=bytes_read,
        original_oi_full_scan_repeated=False,quantity_value_are_distinct=True,
        independent_price_or_trade_outcome_read=False,joint_liquidation_eligibility_evaluated=False,
        strategy_thresholds_selected=False,runtime_authority='NONE',runtime_changes=0,exchange_requests=0,financial_writes=0,
        input_sha256=dict(database=sha(args.database),index_summary=sha(args.index_summary),coverage_readiness=sha(args.coverage_readiness)),
        implementation_sha256=sha(Path(__file__)))
    with args.output.open('x') as stream:json.dump(out,stream,sort_keys=True,indent=2)
    print(json.dumps(out))


if __name__=='__main__':main()
