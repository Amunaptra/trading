"""Later snapshot taxonomy evidence only, never historical membership selection."""
import argparse
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/weekly_relative_strength_20261016')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--coverage',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_cold_output_required')
    paths=sorted((ROOT/'data_lake/market_state/binance_usdm/exchange_info').glob('date=*/observations.jsonl'))
    source=paths[0]
    with source.open('rb') as stream:body=stream.readline(4*1024**2+1)
    if len(body)>4*1024**2:raise ValueError('bounded_snapshot_record')
    record=json.loads(body);instruments={}
    def walk(value):
        if isinstance(value,dict):
            if 'symbol' in value and 'underlyingType' in value:
                symbol=value['symbol']
                info={k:value.get(k) for k in ['symbol','underlyingType','underlyingSubType','contractType','onboardDate','status']}
                if symbol in instruments and instruments[symbol]!=info:raise ValueError('conflicting_snapshot_instrument')
                instruments[symbol]=info
            for nested in value.values():walk(nested)
        elif isinstance(value,list):
            for nested in value:walk(nested)
    walk(record)
    coverage=json.loads(args.coverage.read_bytes());rows=[]
    for week in coverage['weeks']:
        for leg in week['legs']:
            symbol=leg['symbol'];info=instruments.get(symbol)
            rows.append(dict(decision_utc=week['decision_utc'],symbol=symbol,side=leg['side'],
                later_snapshot_instrument=info,historical_type_proved=False))
    out=dict(captured_at=datetime.now(timezone.utc).isoformat(),later_snapshot_path=str(source.relative_to(ROOT)),
      snapshot_record_sha256=hashlib.sha256(body).hexdigest(),snapshot_received_at_ms=record.get('received_at_ms'),
      snapshot_market_environment=record.get('market_environment'),snapshot_source=record.get('source'),
      coverage_sha256=hashlib.sha256(args.coverage.read_bytes()).hexdigest(),
      implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
      leg_reference_type_counts=dict(Counter((r['later_snapshot_instrument'] or {}).get('underlyingType','UNKNOWN') for r in rows)),
      rows=rows,historical_membership_proved=False,selection_changed=False,returns_or_pnl_evaluated=False,
      runtime_authority='NONE',exchange_requests=0,financial_writes=0,runtime_writes=0)
    with args.output.open('x') as stream:json.dump(out,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k!='rows'}))


if __name__=='__main__':main()
