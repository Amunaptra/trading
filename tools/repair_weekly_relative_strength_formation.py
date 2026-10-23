"""Official in-memory replacement of observed rows; full frozen-pool replay."""
import argparse
import ast
from datetime import datetime,timezone
import hashlib
import inspect
import json
from pathlib import Path
import subprocess
from audit_weekly_relative_strength_coverage import select_basket
from reconcile_weekly_relative_strength_raw_points import archive_rows

STAGE=Path('/tmp/weekly_relative_strength_20261016')
CHILD=r"""
import duckdb,hashlib,signal,os
from pathlib import Path
os.nice(15);signal.alarm(165)
root=Path('/srv/ai-server/trading');db=duckdb.connect(':memory:')
db.execute('SET threads=1');db.execute("SET memory_limit='192MB'")
db.execute("SET temp_directory='/tmp/weekly_formation_replay_spill'");db.execute("SET max_temp_directory_size='128MB'")
for name,digest in DATA['pins'].items():
 if hashlib.sha256((root/name).read_bytes()).hexdigest()!=digest:raise ValueError('pinned_input_drift')
db.from_parquet([str(root/name) for name in DATA['pins'] if '/klines/' in name],hive_partitioning=True,union_by_name=True).create_view('hours')
names=['open','high','low','close','volume','close_time','quote_volume','trade_count','taker_buy_base','taker_buy_quote']
db.execute('CREATE TABLE patches(symbol VARCHAR,open_time BIGINT,open DOUBLE,high DOUBLE,low DOUBLE,close DOUBLE,volume DOUBLE,close_time BIGINT,quote_volume DOUBLE,trade_count BIGINT,taker_buy_base DOUBLE,taker_buy_quote DOUBLE)')
db.executemany('INSERT INTO patches VALUES ('+','.join(['?']*12)+')',[(p['symbol'],*p['official_values']) for p in DATA['patches']])
db.execute('CREATE VIEW repaired AS SELECT h.* REPLACE ('+','.join('coalesce(p.'+n+',h.'+n+') AS '+n for n in names)+') FROM hours h LEFT JOIN patches p ON h.symbol=p.symbol AND h.open_time=p.open_time')
sql=FORMATION_SQL.replace('hourly_observed','repaired')
sql=sql.replace('SELECT symbol,week FROM bucketed','SELECT symbol,week,sum(quote_volume) AS prior_quote_volume FROM bucketed')
sql=sql[:sql.index('SELECT c.week,count(*)')]+'''SELECT c.week,c.symbol,c.prior_quote_volume,e.close/b.close-1
 FROM complete c JOIN repaired b ON b.symbol=c.symbol AND b.open_time=c.week-3600000
 AND b.close_time=c.week-1 AND b.close>0 AND isfinite(b.close)
 JOIN repaired e ON e.symbol=c.symbol AND e.open_time=c.week+167*3600000 ORDER BY c.week,c.symbol'''
formed={}
for week,symbol,volume,score in db.execute(sql).fetchall():formed.setdefault(week+604800000,[]).append((symbol,volume,score))
rows=[]
for original in DATA['weeks']:
 decision=int(datetime.fromisoformat(original['decision_utc']).timestamp()*1000)
 candidates=formed.get(decision,[]);status,legs=select_basket(candidates)
 same=legs==[(p['symbol'],p['side']) for p in original['legs']]
 rows.append(dict(decision_utc=original['decision_utc'],selection_equal=same,
   eligible_count_equal=len(candidates)==original['observable_formation_names'],
   original_status=original['selection_status'],replayed_status=status,
   replayed_legs=legs,observable_names=len(candidates)))
print('WEEKLY_REPAIR_JSON='+json.dumps(dict(weeks=rows,all_selections_equal=all(r['selection_equal'] for r in rows),
 all_eligibility_counts_equal=all(r['eligible_count_equal'] for r in rows),
 existing_rows_only=True,missing_formation_rows_added=0,returns_or_pnl_evaluated=False)))
"""


def main():
    parser=argparse.ArgumentParser()
    for key in ['measurement','coverage','plan','acquisition','output']:parser.add_argument('--'+key,type=Path,required=True)
    args=parser.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_cold_output')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    r=json.loads(args.measurement.read_bytes());c=json.loads(args.coverage.read_bytes())
    p=json.loads(args.plan.read_bytes());a=json.loads(args.acquisition.read_bytes())
    for key in ['coverage','plan','acquisition']:
        if r['input_sha256'][key]!=sha(getattr(args,key)):raise ValueError('original_input_chain')
    points=r['parquet_proof']['mismatch_examples']
    if len(points)!=r['parquet_proof']['mismatching_points']:raise ValueError('all_mismatches_required')
    patches=[]
    for point in points:
        symbol,clock=point['key'].rsplit('|',1);clock=int(clock)
        month=datetime.fromtimestamp(clock/1000,timezone.utc).strftime('%Y-%m')
        relative=f'klines/{symbol}/1h/{symbol}-1h-{month}.zip';item=a['files'][relative]
        path=Path(item['path'])
        if item['status']!='VERIFIED' or sha(path)!=item['sha256']:raise ValueError('official_patch_source')
        values=archive_rows(path.read_bytes(),{clock})[clock]
        patches.append(dict(symbol=symbol,open_time=clock,official_values=values,archive_path=str(path),archive_sha256=item['sha256']))
    template=Path(__file__).with_name('inventory_weekly_relative_strength_inputs.py').read_text()
    tree=ast.parse(template)
    child=next(n.value.value for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CHILD' for t in n.targets))
    sql=next(n.value for n in ast.walk(ast.parse(child)) if isinstance(n,ast.Constant) and isinstance(n.value,str) and n.value.startswith('WITH bucketed'))
    data=dict(pins=c['file_content_sha256'],patches=patches,weeks=c['weeks'])
    program='import json\nfrom datetime import datetime\nDATA=json.loads('+repr(json.dumps(data))+')\nFORMATION_SQL='+repr(sql)+'\n'+inspect.getsource(select_basket)+'\n'+CHILD
    proc=subprocess.run(['sudo','docker','exec','-i','-e','PYTHONDONTWRITEBYTECODE=1','ix-trading-v4-manager-1',
        'python','-c','import sys;exec(sys.stdin.read())'],input=program,text=True,capture_output=True,timeout=180)
    if proc.returncode:raise RuntimeError(proc.stderr[-2500:])
    lines=[line.removeprefix('WEEKLY_REPAIR_JSON=') for line in proc.stdout.splitlines() if line.startswith('WEEKLY_REPAIR_JSON=')]
    if len(lines)!=1:raise ValueError('single_repair_proof')
    out=json.loads(lines[0]);out.update(patches=patches,captured_at=datetime.now(timezone.utc).isoformat(),
      input_sha256={key:sha(getattr(args,key)) for key in ['measurement','coverage','plan','acquisition']},
      implementation_sha256=sha(Path(__file__)),runtime_authority='NONE',financial_writes=0,runtime_writes=0)
    with args.output.open('x') as stream:json.dump(out,stream,sort_keys=True,indent=2)
    print(json.dumps({key:value for key,value in out.items() if key not in ['weeks','patches']}))


if __name__=='__main__':main()
