"""Independent Decimal arithmetic from official CSV opens/rates, not components."""
import argparse
import csv
from decimal import Decimal,localcontext
from datetime import datetime
import hashlib
import io
import json
from pathlib import Path
import statistics
import zipfile

STAGE=Path('/tmp/weekly_relative_strength_20261016')


def close(actual,expected,label):
    if actual is None or abs(Decimal(str(actual))-expected)>Decimal('1e-10'):
        raise ValueError('decimal_cash_mismatch:'+label)


def main():
    parser=argparse.ArgumentParser()
    for key in ['result','coverage','plan','acquisition','output']:parser.add_argument('--'+key,type=Path,required=True)
    args=parser.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_cold_verification_required')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    result=json.loads(args.result.read_bytes());coverage=json.loads(args.coverage.read_bytes())
    plan=json.loads(args.plan.read_bytes());acq=json.loads(args.acquisition.read_bytes())
    if result['status']!='UNPROTECTED_FACTOR_DIAGNOSTIC_NOT_PROMOTION':raise ValueError('no_economic_measurement_to_verify')
    for key in ['coverage','plan','acquisition']:
        if result['input_sha256'][key]!=sha(getattr(args,key)):raise ValueError('input_identity')
    prices={};rates={}
    with localcontext() as ctx:
        ctx.prec=40
        for task in plan['tasks']:
            item=acq['files'][task['relative_path']]
            if item['status']!='VERIFIED':continue
            path=Path(item['path'])
            if sha(path)!=item['sha256']:raise ValueError('archive_drift')
            with zipfile.ZipFile(path) as archive:
                member=next(n for n in archive.namelist() if n.endswith('.csv'))
                with archive.open(member) as stream:
                    for row in csv.DictReader(io.TextIOWrapper(stream,encoding='utf-8-sig')):
                        if task['kind']=='klines':prices[(task['symbol'],int(row['open_time']))]=Decimal(row['open'])
                        else:rates[(task['symbol'],int(row['calc_time']))]=Decimal(row['last_funding_rate'])
        if [w['decision_utc'] for w in result['weeks']]!=[w['decision_utc'] for w in coverage['weeks']]:raise ValueError('full_calendar_preserved')
        checked=0;gross_weeks=[];net_weeks={5:[],10:[],20:[]};unknown_weeks=0
        for week,original in zip(result['weeks'],coverage['weeks']):
            if [(l['symbol'],l['side']) for l in week['legs']]!=[(l['symbol'],l['side']) for l in original['legs']]:raise ValueError('frozen_membership')
            start=int(datetime.fromisoformat(week['decision_utc']).timestamp()*1000)+3600000;end=start+604800000
            gross=[];fund=[];turnover=[]
            for leg in week['legs']:
                symbol=leg['symbol'];enter=prices.get((symbol,start));leave=prices.get((symbol,end))
                if enter is None or leave is None:
                    if leg['components'] is not None:raise ValueError('missing_price_not_unknown')
                    continue
                sign=Decimal(1 if leg['side']=='long' else -1)
                g=sign*(leave/enter-1);cash=Decimal(0)
                events=[(t,rate) for (name,t),rate in rates.items() if name==symbol and start<=t<end]
                tasks=[t for t in plan['tasks'] if t['kind']=='fundingRate' and t['symbol']==symbol and any(r['decision_utc']==week['decision_utc'] for r in t['required_by'])]
                known=bool(events) and all(acq['files'][t['relative_path']]['status']=='VERIFIED' for t in tasks)
                for stamp,rate in events:
                    mark_proxy=prices.get((symbol,stamp//3600000*3600000))
                    if mark_proxy is None:known=False
                    else:cash-=sign*rate*mark_proxy/enter
                component=leg['components']
                close(component['gross'],g,symbol+':gross')
                close(component['roundtrip_notional'],1+leave/enter,symbol+':turnover')
                gross.append(g/10);turnover.append((1+leave/enter)/10)
                if known:
                    close(component['funding_proxy'],cash,symbol+':funding');fund.append(cash/10)
                elif component['funding_proxy'] is not None:raise ValueError('funding_unknown_not_zero')
                checked+=1
            if len(gross)!=10:
                if week['gross'] is not None or week['net_proxy']:raise ValueError('missing_leg_not_renormalized')
                unknown_weeks+=bool(week['legs']);continue
            g=sum(gross);close(week['gross'],g,'week:gross');gross_weeks.append(g)
            if len(fund)!=10:
                if week['funding_proxy'] is not None or week['net_proxy']:raise ValueError('missing_funding_not_renormalized')
                unknown_weeks+=1;continue
            funding=sum(fund);close(week['funding_proxy'],funding,'week:funding')
            for bps in [5,10,20]:
                value=g+funding-Decimal(bps)/10000*sum(turnover)
                close(week['net_proxy'][str(bps)],value,'week:net'+str(bps));net_weeks[bps].append(value)
        for name,values,summary in [('gross',gross_weeks,result['aggregate']['gross']),
                 *[(str(b),net_weeks[b],result['aggregate']['net_proxy'][str(b)]) for b in [5,10,20]]]:
            if summary['count']!=len(values):raise ValueError('aggregate_count')
            if values:
                close(summary['mean'],sum(values)/len(values),name+':mean')
                close(summary['median'],statistics.median(values),name+':median')
                if summary['positive_weeks']!=sum(v>0 for v in values):raise ValueError('positive_week_count')
    out=dict(status='DECIMAL_CASH_AND_FROZEN_MEMBERSHIP_VERIFIED',checked_legs=checked,
       checked_price_weeks=len(gross_weeks),checked_proxy_net_weeks={str(k):len(v) for k,v in net_weeks.items()},
       unknown_selected_weeks=unknown_weeks,result_sha256=sha(args.result),implementation_sha256=sha(Path(__file__)),
       proves_executable_strategy=False,runtime_authority='NONE',financial_writes=0)
    with args.output.open('x') as stream:json.dump(out,stream,sort_keys=True,indent=2)
    print(json.dumps(out))


if __name__=='__main__':main()
