"""Bounded cold readiness inventory; no returns, selection, exchange or live edits."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess

STAGE=Path('/tmp/weekly_relative_strength_20261016')
CHILD=r"""
import os,json,hashlib
from pathlib import Path
from datetime import datetime,timezone
import duckdb
os.nice(15)
root=Path('/srv/ai-server/trading');db=duckdb.connect(':memory:')
db.execute("SET threads=1");db.execute("SET memory_limit='192MB'");db.execute("SET TimeZone='UTC'")
out={};all_inventory=[]
for kind,folder,pattern,clock in [
 ('hourly','klines','symbol=*/timeframe=1h/year=*/month=*/data.parquet','open_time'),
 ('funding','funding','symbol=*/year=*/month=*/data.parquet','timestamp')]:
 base=root/'data_lake/parquet/binance_um'/folder;paths=sorted(base.glob(pattern))
 if not 0<len(paths)<=12000:raise ValueError('bounded_existing_parquet_files')
 inventory=[dict(path=str(p.relative_to(root)),bytes=p.stat().st_size,mtime_ns=p.stat().st_mtime_ns) for p in paths]
 if sum(x['bytes'] for x in inventory)>512*1024**2:raise ValueError('bounded_parquet_bytes')
 all_inventory.extend(inventory);table=kind+'_observed'
 # A view over explicit existing files; no write to the lake or cache.
 db.from_parquet([str(p) for p in paths],hive_partitioning=True,union_by_name=True).create_view(table)
 schema=db.execute('DESCRIBE '+table).fetchall();columns=[x[0] for x in schema]
 count,symbols,first,last=db.execute(f'SELECT count(*),count(DISTINCT symbol),min({clock}),max({clock}) FROM {table}').fetchone()
 distinct=db.execute(f'SELECT count(DISTINCT (symbol,{clock})) FROM {table}').fetchone()[0]
 out[kind]=dict(files=len(paths),bytes=sum(x['bytes'] for x in inventory),rows=count,symbols=symbols,
   minimum_event=first,maximum_event=last,duplicate_key_rows=count-distinct,columns=columns,
   column_types={x[0]:x[1] for x in schema},has_row_level_market_environment='market_environment' in columns)
 if kind=='hourly':
  eligible=db.execute('''WITH bucketed AS (
   SELECT *,cast(floor((open_time-345600000)/604800000)*604800000+345600000 AS BIGINT) AS week
   FROM hourly_observed), complete AS (
   SELECT symbol,week FROM bucketed GROUP BY symbol,week
   HAVING count(*)=168 AND count(DISTINCT open_time)=168 AND min(open_time)=week
    AND max(open_time)=week+167*3600000
    AND count_if(open_time IS NULL OR close_time IS NULL OR open_time%3600000<>0 OR close_time<>open_time+3599999
        OR close IS NULL OR NOT isfinite(close) OR close<=0
        OR quote_volume IS NULL OR NOT isfinite(quote_volume) OR quote_volume<0)=0
    AND sum(quote_volume)>0)
   SELECT c.week,count(*) FROM complete c JOIN hourly_observed b
    ON b.symbol=c.symbol AND b.open_time=c.week-3600000
    AND b.close_time=c.week-1 AND b.close>0 AND isfinite(b.close)
   GROUP BY c.week ORDER BY c.week''').fetchall()
  out['weekly_formation_coverage']=[dict(decision_utc=datetime.fromtimestamp((week+604800000)/1000,timezone.utc).isoformat(),observable_symbols=n,has_25_formation_names=n>=25) for week,n in eligible]
  out['invalid_hourly_rows']=db.execute('''SELECT count(*) FROM hourly_observed WHERE
   open_time IS NULL OR close_time IS NULL OR open_time%3600000<>0 OR close_time<>open_time+3599999 OR close IS NULL
   OR NOT isfinite(close) OR close<=0 OR quote_volume IS NULL
   OR NOT isfinite(quote_volume) OR quote_volume<0''').fetchone()[0]
 current=[dict(path=str(p.relative_to(root)),bytes=p.stat().st_size,mtime_ns=p.stat().st_mtime_ns) for p in paths]
 if current!=inventory:raise ValueError('inputs_changed_during_readonly_inventory')
out.update(file_metadata=all_inventory,metadata_inventory_sha256=hashlib.sha256(json.dumps(all_inventory,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
 file_contents_pinned=False,source_market_provenance_established=False,
 outcome_prices_or_returns_evaluated=False,whole_historical_listing_universe_proved=False,
 financial_writes=0,exchange_requests=0,runtime_writes=0,runtime_authority='NONE')
print('WEEKLY_INVENTORY_JSON='+json.dumps(out,sort_keys=True))
"""


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_cold_stage_inventory_required')
    result=subprocess.run(['sudo','docker','exec','-i','-e','PYTHONDONTWRITEBYTECODE=1',
        'ix-trading-v4-manager-1','python','-c',CHILD],text=True,capture_output=True,timeout=180)
    if result.returncode:raise RuntimeError('readonly_inventory_failed:'+result.stderr[-2200:])
    payloads=[line.removeprefix('WEEKLY_INVENTORY_JSON=') for line in result.stdout.splitlines()
              if line.startswith('WEEKLY_INVENTORY_JSON=')]
    if len(payloads)!=1:raise ValueError('exactly_one_inventory_payload_required')
    out=json.loads(payloads[0]);out['captured_at']=datetime.now(timezone.utc).isoformat()
    out['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open('x',encoding='utf-8') as stream:json.dump(out,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in out.items() if k not in ('file_metadata','weekly_formation_coverage')}))
    print(json.dumps(dict(formation_weeks=len(out['weekly_formation_coverage']),
        formation_weeks_with_25_names=sum(x['has_25_formation_names'] for x in out['weekly_formation_coverage']),
        first=out['weekly_formation_coverage'][0],last=out['weekly_formation_coverage'][-1])))


if __name__=='__main__':main()
