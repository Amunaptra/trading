"""Cold frozen-membership and valuation-coverage audit; never computes outcomes."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess
from datetime import datetime, timezone

STAGE=Path('/tmp/weekly_relative_strength_20261016')


def select_basket(rows):
    """Input is formation-only (symbol, quote volume, past return)."""
    if len({r[0] for r in rows})!=len(rows):raise ValueError('duplicate_formation_symbol')
    if len(rows)<25:return 'INSUFFICIENT_FORMATION',[]
    pool=sorted(rows,key=lambda r:(-r[1],r[0]))[:25]
    ranked=sorted(pool,key=lambda r:(r[2],r[0]))
    if ranked[0][2]==ranked[-1][2]:return 'NO_MEASURABLE_SELECTION',[]
    return 'SELECTED',[(r[0],'short') for r in ranked[:5]]+[(r[0],'long') for r in ranked[-5:]]


CHILD=r"""
import ast,json,hashlib,os,math,signal
from pathlib import Path
from datetime import datetime,timezone
import duckdb
os.nice(15)
signal.alarm(165)
root=Path('/srv/ai-server/trading'); db=duckdb.connect(':memory:')
db.execute("SET threads=1");db.execute("SET memory_limit='192MB'");db.execute("SET TimeZone='UTC'")
inventory=INPUT
hashes={};paths_by_kind={'hourly':[],'funding':[]}
for item in inventory['file_metadata']:
 p=root/item['path'];stat=p.stat()
 if (stat.st_size,stat.st_mtime_ns)!=(item['bytes'],item['mtime_ns']):raise ValueError('inventory_drift:'+item['path'])
 hashes[item['path']]=hashlib.sha256(p.read_bytes()).hexdigest()
 paths_by_kind['hourly' if '/klines/' in item['path'] else 'funding'].append(str(p))
for kind,paths in paths_by_kind.items():
 db.from_parquet(paths,hive_partitioning=True,union_by_name=True).create_view(kind+'_observed')
if db.execute('SELECT count(*)-count(DISTINCT (symbol,open_time)) FROM hourly_observed').fetchone()[0]:raise ValueError('duplicate_hour_keys')
sql=FORMATION_SQL
sql=sql.replace('SELECT symbol,week FROM bucketed','SELECT symbol,week,sum(quote_volume) AS prior_quote_volume FROM bucketed')
sql=sql[:sql.index('SELECT c.week,count(*)')]+'''SELECT c.week,c.symbol,c.prior_quote_volume,e.close/b.close-1 AS formation_return
 FROM complete c JOIN hourly_observed b ON b.symbol=c.symbol AND b.open_time=c.week-3600000
 AND b.close_time=c.week-1 AND b.close>0 AND isfinite(b.close)
 JOIN hourly_observed e ON e.symbol=c.symbol AND e.open_time=c.week+167*3600000
 ORDER BY c.week,c.symbol'''
formed={}
for week,symbol,volume,ret in db.execute(sql).fetchall():
 if not math.isfinite(ret):raise ValueError('nonfinite_formation_score')
 formed.setdefault(week+604800000,[]).append((symbol,volume,ret))
# Materialize only three columns once, in bounded memory. Do not rescan
# thousands of Parquet files for every selected leg.
db.execute('CREATE TABLE hourly_cached AS SELECT symbol,open_time,open FROM hourly_observed')
db.execute('CREATE TABLE funding_cached AS SELECT symbol,timestamp,funding_rate FROM funding_observed')
first,last=db.execute('SELECT min(open_time),max(open_time) FROM hourly_cached').fetchone()
W=604800000;H=3600000;offset=345600000
decision=((first-offset+W-1)//W)*W+offset
out=[]
while decision<=last:
 candidates=formed.get(decision,[]);status,basket=select_basket(candidates)
 row=dict(decision_utc=datetime.fromtimestamp(decision/1000,timezone.utc).isoformat(),
          observable_formation_names=len(candidates),selection_status=status,legs=[])
 entry=decision+H;exit=entry+W
 for symbol,side in basket:
  prices=db.execute('''SELECT open_time, count(*),count_if(open IS NOT NULL AND isfinite(open) AND open>0)
   FROM hourly_cached WHERE symbol=? AND open_time IN (?,?) GROUP BY open_time''',[symbol,entry,exit]).fetchall()
  pc={t:(n,valid) for t,n,valid in prices}
  n,unique=db.execute('SELECT count(*),count(DISTINCT open_time) FROM hourly_cached WHERE symbol=? AND open_time>=? AND open_time<?',[symbol,entry,exit]).fetchone()
  funds=db.execute('SELECT timestamp,funding_rate FROM funding_cached WHERE symbol=? AND timestamp>=? AND timestamp<? ORDER BY timestamp',[symbol,entry,exit]).fetchall()
  valid_funding=all(rate is not None and math.isfinite(rate) for _,rate in funds)
  gaps=[(b[0]-a[0])/H for a,b in zip(funds,funds[1:])]
  # File presence is only a locator; it is not row-value or origin proof.
  required_days=sorted({datetime.fromtimestamp(t/1000,timezone.utc).strftime('%Y-%m-%d') for t in [decision-W-H,decision-H,entry,exit]})
  locators=[]
  for day in required_days:
   p=root/'data_lake/raw/binance_um/daily/klines'/symbol/'1h'/f'{symbol}-1h-{day}.zip'
   locators.append(dict(day=day,daily_archive_present=p.is_file()))
  row['legs'].append(dict(symbol=symbol,side=side,entry_bar_valid=pc.get(entry)==(1,1),
   exit_bar_valid=pc.get(exit)==(1,1),holding_hour_rows=n,holding_unique_hours=unique,
   funding_events=len(funds),funding_rates_finite=valid_funding,
   max_observed_funding_gap_hours=max(gaps) if gaps else None,
   first_funding_ms=funds[0][0] if funds else None,last_funding_ms=funds[-1][0] if funds else None,
   settlement_mark_available=False,funding_completeness_proved=False,raw_archive_locators=locators))
 out.append(row);decision+=W
for item in inventory['file_metadata']:
 p=root/item['path'];stat=p.stat()
 if (stat.st_size,stat.st_mtime_ns)!=(item['bytes'],item['mtime_ns']):raise ValueError('inputs_changed_during_audit')
print('WEEKLY_COVERAGE_JSON='+json.dumps(dict(weeks=out,file_content_sha256=hashes,
 runtime_authority='NONE',exchange_requests=0,runtime_writes=0,financial_writes=0,
 returns_or_pnl_evaluated=False,raw_values_reconciled=False,historical_listing_universe_proved=False)))
"""


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--inventory',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_cold_result_required')
    inv=json.loads(args.inventory.read_bytes())
    source=Path(__file__).with_name('inventory_weekly_relative_strength_inputs.py').read_text()
    tree=ast.parse(source)
    child=next(n.value.value for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CHILD' for t in n.targets))
    sql=next(n.value for n in ast.walk(ast.parse(child)) if isinstance(n,ast.Constant) and isinstance(n.value,str) and n.value.startswith('WITH bucketed'))
    import inspect
    program='INPUT='+repr(inv)+'\nFORMATION_SQL='+repr(sql)+'\n'+inspect.getsource(select_basket)+'\n'+CHILD
    proc=subprocess.run(['sudo','docker','exec','-i','-e','PYTHONDONTWRITEBYTECODE=1',
                         'ix-trading-v4-manager-1','python','-c','import sys; exec(sys.stdin.read())'],input=program,text=True,capture_output=True,timeout=180)
    if proc.returncode:raise RuntimeError(proc.stderr[-2500:])
    lines=[s.removeprefix('WEEKLY_COVERAGE_JSON=') for s in proc.stdout.splitlines() if s.startswith('WEEKLY_COVERAGE_JSON=')]
    if len(lines)!=1:raise ValueError('single_result_required')
    out=json.loads(lines[0]);out.update(captured_at=datetime.now(timezone.utc).isoformat(),
     implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
     inventory_sha256=hashlib.sha256(args.inventory.read_bytes()).hexdigest(),
     formation_implementation_sha256=hashlib.sha256(source.encode()).hexdigest())
    with args.output.open('x') as stream:json.dump(out,stream,sort_keys=True,indent=2)
    legs=[leg for week in out['weeks'] for leg in week['legs']]
    print(json.dumps(dict(scheduled_dates=len(out['weeks']),selected_dates=sum(bool(w['legs']) for w in out['weeks']),
       selected_legs=len(legs),valid_entries=sum(l['entry_bar_valid'] for l in legs),valid_exits=sum(l['exit_bar_valid'] for l in legs),
       complete_168h_leg_paths=sum(l['holding_hour_rows']==l['holding_unique_hours']==168 for l in legs),
       no_funding_rows=sum(l['funding_events']==0 for l in legs),returns_or_pnl_evaluated=False)))


if __name__=='__main__':main()
