"""One pre-specified cold factor diagnostic; never creates executable plans."""
import argparse
import csv
from datetime import datetime,timezone
import hashlib
import io
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import zipfile

STAGE=Path('/tmp/weekly_relative_strength_20261016')
H=3600000;W=168*H;FRICTION_BPS=(5,10,20)


def leg_components(side,entry,exit,funding_price_rates):
    if side not in ('long','short') or not all(math.isfinite(p) and p>0 for p in (entry,exit)):raise ValueError('valid_side_prices')
    sign=1 if side=='long' else -1
    gross=sign*(exit/entry-1)
    funding=None if funding_price_rates is None else -sign*sum(price/entry*rate for price,rate in funding_price_rates)
    return dict(gross=gross,funding_proxy=funding,roundtrip_notional=1+exit/entry)


def basket_components(components):
    out=dict(gross=None,funding_proxy=None,net_proxy={})
    if len(components)!=10 or any(c is None for c in components):return out
    out['gross']=sum(.1*c['gross'] for c in components)
    if any(c['funding_proxy'] is None for c in components):return out
    out['funding_proxy']=sum(.1*c['funding_proxy'] for c in components)
    turnover=sum(.1*c['roundtrip_notional'] for c in components)
    out['net_proxy']={str(bps):out['gross']+out['funding_proxy']-bps/10000*turnover for bps in FRICTION_BPS}
    return out


def formation_source_ready(proof):
    # Membership depends on formation, not later outcome-cache imperfections.
    # Holding values come from the declared verified official source; all old
    # cache conflicts remain visible but cannot veto an authoritative repair.
    present=all(proof[key]==0 for key in ['missing_parquet_formation_points','missing_official_formation_points'])
    return present and (proof['mismatching_formation_points']==0 or proof.get('formation_repair_selection_equal') is True)


PARQUET_CHILD=r"""
import duckdb,math,os,signal
from pathlib import Path
os.nice(15);signal.alarm(165)
root=Path('/srv/ai-server/trading');db=duckdb.connect(':memory:')
db.execute('SET threads=1');db.execute("SET memory_limit='192MB'")
for name,digest in DATA['pins'].items():
 if hashlib.sha256((root/name).read_bytes()).hexdigest()!=digest:raise ValueError('pinned_parquet_drift')
paths=[str(root/name) for name in DATA['pins'] if '/klines/' in name]
db.from_parquet(paths,hive_partitioning=True,union_by_name=True).create_view('hours')
db.execute('CREATE TABLE requested(symbol VARCHAR,open_time BIGINT)')
db.executemany('INSERT INTO requested VALUES (?,?)',[(key.rsplit('|',1)[0],int(key.rsplit('|',1)[1])) for key in DATA['expected']])
seen=set();bad=[];bad_count=0;formation=set(DATA['formation']);bad_formation=0;partial_shapes=0
for row in db.execute('''SELECT h.symbol,h.open_time,h.open,h.high,h.low,h.close,h.volume,h.close_time,
 h.quote_volume,h.trade_count,h.taker_buy_base,h.taker_buy_quote FROM hours h JOIN requested r
 ON h.symbol=r.symbol AND h.open_time=r.open_time''').fetchall():
 key=row[0]+'|'+str(row[1])
 if key in seen:raise ValueError('duplicate_selected_parquet_row')
 seen.add(key);raw=DATA['expected'][key]
 differences=[i for i,(a,b) in enumerate(zip(raw,row[1:])) if a is None or b is None or not math.isfinite(a) or not math.isfinite(b) or not math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-12)]
 if differences:
  bad_count+=1
  bad_formation+=key in formation
  partial=all(row[1:][i]<=raw[i] for i in [2,5,7,8,9,10]) and row[1:][3]>=raw[3] and row[1:][1]==raw[1]
  partial_shapes+=partial
  if len(bad)<30:bad.append(dict(key=key,fields=differences,is_formation=key in formation,partial_accumulation_shape=partial))
missing=set(DATA['expected'])-seen
print('WEEKLY_PARQUET_JSON='+json.dumps(dict(official_expected_points=len(DATA['expected']),
 parquet_observed_points=len(seen),missing_parquet_points=len(missing),
 missing_parquet_formation_points=len(missing&formation),mismatching_points=bad_count,
 mismatching_formation_points=bad_formation,partial_accumulation_shape_count=partial_shapes,mismatch_examples=bad)))
"""


def main():
    parser=argparse.ArgumentParser()
    for name in ['coverage','plan','acquisition','protocol','output']:parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--formation-repair',type=Path)
    args=parser.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_cold_output_required')
    if os.name=='posix':
        import resource
        os.nice(15);resource.setrlimit(resource.RLIMIT_AS,(768*1024**2,768*1024**2))
    coverage=json.loads(args.coverage.read_bytes());plan=json.loads(args.plan.read_bytes());acq=json.loads(args.acquisition.read_bytes())
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    if acq['state'] not in ['COMPLETE','COMPLETE_WITH_UNAVAILABLE'] or len(acq['files'])!=plan['task_count']:raise ValueError('terminal_complete_acquisition_required')
    if acq['plan_sha256']!=sha(args.plan) or plan['coverage_sha256']!=sha(args.coverage):raise ValueError('frozen_input_chain')
    wanted={};formation=set()
    for week in coverage['weeks']:
        decision=int(datetime.fromisoformat(week['decision_utc']).timestamp()*1000)
        for leg in week['legs']:
            symbol=leg['symbol']
            form=list(range(decision-W-H,decision,H))
            clocks=form+list(range(decision+H,decision+H+W+1,H))
            wanted.setdefault(symbol,set()).update(clocks)
            formation.update(symbol+'|'+str(t) for t in form)
    prices={};funding={};file_hashes={}
    for task in plan['tasks']:
        item=acq['files'][task['relative_path']]
        if item['status']!='VERIFIED':continue
        path=Path(item['path'])
        if sha(path)!=item['sha256']:raise ValueError('official_archive_drift')
        file_hashes[str(path)]=item['sha256'];symbol=task['symbol']
        with zipfile.ZipFile(path) as archive:
            member=next(n for n in archive.namelist() if n.endswith('.csv'))
            with archive.open(member) as stream:
                for row in csv.DictReader(io.TextIOWrapper(stream,encoding='utf-8-sig')):
                    if task['kind']=='fundingRate':
                        key=(symbol,int(row['calc_time']));value=(float(row['last_funding_rate']),int(row['funding_interval_hours']))
                        if key in funding and funding[key]!=value:raise ValueError('official_funding_conflict')
                        funding[key]=value
                    else:
                        clock=int(row['open_time'])
                        if clock not in wanted[symbol]:continue
                        values=[float(row[k]) for k in ['open_time','open','high','low','close','volume','close_time','quote_volume','count','taker_buy_volume','taker_buy_quote_volume']]
                        key=symbol+'|'+str(clock)
                        if key in prices and prices[key]!=values:raise ValueError('official_hour_conflict')
                        prices[key]=values
    payload=dict(pins=coverage['file_content_sha256'],expected=prices,formation=sorted(formation))
    program='import json,hashlib\nDATA=json.loads('+repr(json.dumps(payload))+')\n'+PARQUET_CHILD
    child=subprocess.run(['sudo','docker','exec','-i','-e','PYTHONDONTWRITEBYTECODE=1','ix-trading-v4-manager-1',
        'python','-c','import sys;exec(sys.stdin.read())'],input=program,text=True,capture_output=True,timeout=180)
    if child.returncode:raise RuntimeError(child.stderr[-2500:])
    proof_lines=[line.removeprefix('WEEKLY_PARQUET_JSON=') for line in child.stdout.splitlines() if line.startswith('WEEKLY_PARQUET_JSON=')]
    if len(proof_lines)!=1:raise ValueError('single_parquet_proof')
    proof=json.loads(proof_lines[0]);proof['missing_official_formation_points']=len(formation-set(prices))
    if args.formation_repair:
        repair=json.loads(args.formation_repair.read_bytes())
        for name in ['coverage','plan','acquisition']:
            if repair['input_sha256'][name]!=sha(getattr(args,name)):raise ValueError('repair_input_identity')
        if not (repair['all_selections_equal'] and repair['all_eligibility_counts_equal'] and repair['existing_rows_only'] and repair['missing_formation_rows_added']==0):raise ValueError('full_formation_repair_replay')
        patch_keys={p['symbol']+'|'+str(p['open_time']) for p in repair['patches']}
        if len(proof['mismatch_examples'])!=proof['mismatching_points'] or patch_keys!={p['key'] for p in proof['mismatch_examples']}:raise ValueError('all_conflicts_repaired')
        for patch in repair['patches']:
            key=patch['symbol']+'|'+str(patch['open_time'])
            if prices.get(key)!=patch['official_values']:raise ValueError('repair_official_values')
        proof['formation_repair_selection_equal']=True
    source_ready=formation_source_ready(proof)
    weeks=[]
    for week in coverage['weeks']:
        decision=int(datetime.fromisoformat(week['decision_utc']).timestamp()*1000);entry=decision+H;exit=entry+W
        result=dict(decision_utc=week['decision_utc'],selection_status=week['selection_status'],legs=[],gross=None,funding_proxy=None,net_proxy={})
        for leg in week['legs']:
            symbol=leg['symbol'];side=leg['side'];key=lambda t:symbol+'|'+str(t)
            enter=prices.get(key(entry));leave=prices.get(key(exit))
            events=sorted((t,rate,interval) for (name,t),(rate,interval) in funding.items() if name==symbol and entry<=t<exit)
            required=[task for task in plan['tasks'] if task['kind']=='fundingRate' and task['symbol']==symbol and any(r['decision_utc']==week['decision_utc'] for r in task['required_by'])]
            known=bool(events) and all(acq['files'][task['relative_path']]['status']=='VERIFIED' for task in required)
            cash=[]
            for stamp,rate,interval in events:
                price=prices.get(key(stamp//H*H))
                if price is None:known=False
                else:cash.append((price[1],rate))
            gaps=[(b[0]-a[0])/H for a,b in zip(events,events[1:])]
            item=dict(symbol=symbol,side=side,official_formation_rows=sum(key(t) in prices for t in range(decision-W-H,decision,H)),
                official_holding_rows=sum(key(t) in prices for t in range(entry,exit,H)),
                entry_present=enter is not None,exit_present=leave is not None,
                funding_events=len(events),funding_proxy_available=known,declared_funding_intervals=sorted({e[2] for e in events}),
                max_observed_funding_gap_hours=max(gaps) if gaps else None,components=None)
            if source_ready and enter is not None and leave is not None:
                item['components']=leg_components(side,enter[1],leave[1],cash if known else None)
            result['legs'].append(item)
        components=[leg['components'] for leg in result['legs']]
        result.update(basket_components(components))
        weeks.append(result)
    def summary(values):
        return dict(count=len(values),mean=statistics.mean(values),median=statistics.median(values),positive_weeks=sum(v>0 for v in values)) if values else dict(count=0)
    out=dict(status='UNPROTECTED_FACTOR_DIAGNOSTIC_NOT_PROMOTION' if source_ready else 'SOURCE_NOT_READY_NO_RETURN_MEASUREMENT',
        captured_at=datetime.now(timezone.utc).isoformat(),parquet_proof=proof,weeks=weeks,
        aggregate=dict(selected_weeks=sum(bool(w['legs']) for w in weeks),gross=summary([w['gross'] for w in weeks if w['gross'] is not None]),
            net_proxy={str(bps):summary([w['net_proxy'][str(bps)] for w in weeks if str(bps) in w['net_proxy']]) for bps in FRICTION_BPS}),
        file_sha256=file_hashes,input_sha256={name:sha(getattr(args,name)) for name in ['coverage','plan','acquisition','protocol']},
        implementation_sha256=sha(Path(__file__)),runtime_authority='NONE',exchange_api_requests=0,financial_writes=0,
        actual_settlement_mark_used=False,actual_fees_or_fills_modelled=False,protective_policy_modelled=False,
        historical_listing_membership_proved=False,all_nonselected_ranking_inputs_reconciled=False)
    if args.formation_repair:out['input_sha256']['formation_repair']=sha(args.formation_repair)
    with args.output.open('x') as stream:json.dump(out,stream,sort_keys=True,indent=2)
    print(json.dumps(dict(status=out['status'],parquet_proof=proof,aggregate=out['aggregate'])))


if __name__=='__main__':main()
