"""Reconcile four declared bar boundaries per selected leg; no PnL calculation."""
import argparse
import hashlib
import inspect
import json
from pathlib import Path
import subprocess
from datetime import datetime,timezone

STAGE=Path('/tmp/weekly_relative_strength_20261016')


def archive_rows(body,wanted):
    import csv,io,zipfile
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        names=[n for n in archive.namelist() if n.endswith('.csv')]
        if len(names)!=1:raise ValueError('one_archive_csv_required')
        if archive.getinfo(names[0]).file_size>4*1024**2:raise ValueError('bounded_csv_bytes')
        result={}
        with archive.open(names[0]) as stream:
            for row in csv.reader(io.TextIOWrapper(stream,encoding='utf-8-sig')):
                if not row or row[0].lower().replace(' ','_')=='open_time':continue
                timestamp=int(row[0])
                if timestamp not in wanted:continue
                if timestamp in result:raise ValueError('duplicate_raw_time')
                result[timestamp]=[float(v) for v in row[:11]]
        return result


CHILD=r"""
import os,signal,json,hashlib,math
from pathlib import Path
from datetime import datetime,timezone
import duckdb
os.nice(15);signal.alarm(165)
root=Path('/srv/ai-server/trading');db=duckdb.connect(':memory:')
db.execute("SET threads=1");db.execute("SET memory_limit='192MB'")
needed={}
for week in COVERAGE['weeks']:
 t=int(datetime.fromisoformat(week['decision_utc']).timestamp()*1000)
 for leg in week['legs']:
  for role,clock in [('formation_start',t-604800000-3600000),('formation_end',t-3600000),('entry',t+3600000),('exit',t+604800000+3600000)]:
   needed.setdefault((leg['symbol'],clock),[]).append(dict(decision_utc=week['decision_utc'],role=role))
db.execute('CREATE TABLE requested(symbol VARCHAR,open_time BIGINT)')
db.executemany('INSERT INTO requested VALUES (?,?)',list(needed))
paths=[root/name for name in COVERAGE['file_content_sha256'] if '/klines/' in name]
for p in paths:
 if hashlib.sha256(p.read_bytes()).hexdigest()!=COVERAGE['file_content_sha256'][str(p.relative_to(root))]:raise ValueError('pinned_parquet_drift')
db.from_parquet([str(p) for p in paths],hive_partitioning=True,union_by_name=True).create_view('hours')
observed={}
for values in db.execute('''SELECT h.symbol,h.open_time,h.open,h.high,h.low,h.close,h.volume,h.close_time,
 h.quote_volume,h.trade_count,h.taker_buy_base,h.taker_buy_quote
 FROM hours h JOIN requested r ON h.symbol=r.symbol AND h.open_time=r.open_time''').fetchall():
 key=values[:2]
 if key in observed:raise ValueError('duplicate_parquet_point')
 observed[key]=list(values[1:])
archive_points={};records={}
for key,roles in needed.items():
 symbol,clock=key;day=datetime.fromtimestamp(clock/1000,timezone.utc).strftime('%Y-%m-%d');month=day[:7]
 daily=root/'data_lake/raw/binance_um/daily/klines'/symbol/'1h'/f'{symbol}-1h-{day}.zip'
 monthly=root/'data_lake/raw/binance_um/monthly/klines'/symbol/'1h'/f'{symbol}-1h-{month}.zip'
 sources=[p for p in (daily,monthly) if p.is_file()]
 records[key]=dict(symbol=symbol,open_time=clock,roles=roles,parquet_present=key in observed,sources=[])
 for p in sources:archive_points.setdefault(p,set()).add(clock)
if len(archive_points)>2000 or sum(p.stat().st_size for p in archive_points)>64*1024**2:raise ValueError('bounded_raw_archive_read')
pins={};source_facts={}
for p,clocks in archive_points.items():
 body=p.read_bytes();name=str(p.relative_to(root));pins[name]=hashlib.sha256(body).hexdigest()
 source_facts[p]=archive_rows(body,clocks)
for key,row in records.items():
 symbol,clock=key;stamp=datetime.fromtimestamp(clock/1000,timezone.utc);day=stamp.strftime('%Y-%m-%d');month=day[:7]
 for p in (root/'data_lake/raw/binance_um/daily/klines'/symbol/'1h'/f'{symbol}-1h-{day}.zip',root/'data_lake/raw/binance_um/monthly/klines'/symbol/'1h'/f'{symbol}-1h-{month}.zip'):
  if p not in source_facts:continue
  raw=source_facts[p].get(clock);bar=observed.get(key)
  mismatches=[]
  if raw is not None and bar is not None:
   mismatches=[i for i,(a,b) in enumerate(zip(raw,bar)) if a is None or b is None or not math.isfinite(a) or not math.isfinite(b) or not math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-12)]
  row['sources'].append(dict(path=str(p.relative_to(root)),raw_point_present=raw is not None,
      fields_match=raw is not None and bar is not None and not mismatches,mismatched_field_indexes=mismatches))
 rows=row['sources']
 row['all_present_sources_match']=bool(rows) and all(s['fields_match'] for s in rows)
print('WEEKLY_RAW_JSON='+json.dumps(dict(points=list(records.values()),raw_archive_sha256=pins,
 all_formation_rows_reconciled=False,ranking_universe_reconciled=False,
 public_origin_independently_authenticated=False,returns_or_pnl_evaluated=False,
 financial_writes=0,runtime_writes=0,exchange_requests=0,runtime_authority='NONE')))
"""


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--coverage',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_cold_output_required')
    coverage=json.loads(args.coverage.read_bytes())
    program='COVERAGE='+repr(coverage)+'\n'+inspect.getsource(archive_rows)+'\n'+CHILD
    proc=subprocess.run(['sudo','docker','exec','-i','-e','PYTHONDONTWRITEBYTECODE=1','ix-trading-v4-manager-1',
       'python','-c','import sys;exec(sys.stdin.read())'],input=program,text=True,capture_output=True,timeout=180)
    if proc.returncode:raise RuntimeError(proc.stderr[-2500:])
    lines=[s.removeprefix('WEEKLY_RAW_JSON=') for s in proc.stdout.splitlines() if s.startswith('WEEKLY_RAW_JSON=')]
    if len(lines)!=1:raise ValueError('single_payload_required')
    out=json.loads(lines[0]);out.update(captured_at=datetime.now(timezone.utc).isoformat(),
       coverage_sha256=hashlib.sha256(args.coverage.read_bytes()).hexdigest(),
       implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with args.output.open('x') as stream:json.dump(out,stream,sort_keys=True,indent=2)
    print(json.dumps(dict(points=len(out['points']),parquet_present=sum(p['parquet_present'] for p in out['points']),
       raw_archives=len(out['raw_archive_sha256']),all_present_sources_match=sum(p['all_present_sources_match'] for p in out['points']),
       no_raw_locator=sum(not p['sources'] for p in out['points']),
       field_mismatches=sum(bool(s['mismatched_field_indexes']) for p in out['points'] for s in p['sources']))))


if __name__=='__main__':main()
