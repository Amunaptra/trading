"""Freeze exact monthly archive scope from every already-selected leg."""
import argparse
from datetime import datetime,timedelta,timezone
import hashlib
import json
from pathlib import Path

BASE='https://data.binance.vision/data/futures/um/monthly'


def months_between(first,last):
    value=first.replace(day=1,hour=0,minute=0,second=0,microsecond=0)
    result=[]
    while value<=last:
        result.append(value.strftime('%Y-%m'))
        value=value.replace(year=value.year+1,month=1) if value.month==12 else value.replace(month=value.month+1)
    return result


def make_plan(coverage):
    tasks={}
    for week in coverage['weeks']:
        decision=datetime.fromisoformat(week['decision_utc']).astimezone(timezone.utc)
        for leg in week['legs']:
            symbol=leg['symbol']
            if not symbol.endswith('USDT') or any(char in symbol for char in '/\\.'):raise ValueError('safe_historical_symbol_required')
            ranges={
                'klines':(decision-timedelta(days=7,hours=1),decision+timedelta(days=7,hours=1)),
                'fundingRate':(decision+timedelta(hours=1),decision+timedelta(days=7,hours=1,microseconds=-1000)),
            }
            for kind,(first,last) in ranges.items():
                for month in months_between(first,last):
                    suffix=f'{symbol}-1h-{month}.zip' if kind=='klines' else f'{symbol}-fundingRate-{month}.zip'
                    relative=f'{kind}/{symbol}/1h/{suffix}' if kind=='klines' else f'{kind}/{symbol}/{suffix}'
                    task=tasks.setdefault(relative,dict(relative_path=relative,kind=kind,symbol=symbol,month=month,
                         url=BASE+'/'+relative,required_by=[]))
                    task['required_by'].append(dict(decision_utc=week['decision_utc'],side=leg['side']))
    values=[tasks[key] for key in sorted(tasks)]
    if len(values)>1000:raise ValueError('bounded_archive_count')
    return dict(schema_version='WeeklyRelativeStrengthArchivePlanV1',tasks=values,
        domain='FROZEN_MIXED_USDM_V1_NOT_CRYPTO_ONLY',selection_changed=False,
        task_count=len(values),max_file_bytes=4*1024**2,max_total_bytes=64*1024**2,
        max_cdn_requests=2*len(values),workers=1,exchange_api_requests=0,
        existing_raw_root_read_only=True,runtime_authority='NONE',financial_writes=0)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--coverage',type=Path,required=True)
    parser.add_argument('--contract',type=Path,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('new_plan_required')
    out=make_plan(json.loads(args.coverage.read_bytes()))
    out.update(coverage_sha256=hashlib.sha256(args.coverage.read_bytes()).hexdigest(),
       contract_sha256=hashlib.sha256(args.contract.read_bytes()).hexdigest(),
       implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
       created_at=datetime.now(timezone.utc).isoformat())
    with args.output.open('x',encoding='utf-8') as stream:json.dump(out,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k!='tasks'}))


if __name__=='__main__':main()
