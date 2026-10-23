"""Same-clock PUBLIC Last/Mark diagnostic, never an executable PnL replay."""
import argparse
from collections import Counter
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path

from tools.collect_successor_same_clock_public import validate
from tools.analyze_successor_post_clock_sources_20261017 import EPOCH_PIN


def analyze(epoch, observations, source_analysis, last_paths):
    if (observations.get('state')!='COMPLETE' or observations.get('cohort_sha256')!=EPOCH_PIN
        or observations.get('cli_invocations')!=8 or len(observations['rows'])!=8
        or len(epoch['owners'])!=8 or observations.get('signed_requests')!=0
        or observations.get('price_type')!='MARK_PRICE'
        or observations.get('market_environment')!='binance_usdm_public'):
        raise ValueError('complete_unsigned_public_mark_epoch_required')
    prices={r['candidate']:r for r in observations['rows']}
    native={r['candidate']:r for r in source_analysis['rows']}
    lasts={r['candidate']:r for r in last_paths['rows']}
    if any(len(rows)!=8 for rows in (prices,native,lasts)) or len({r['candidate'] for r in epoch['owners']})!=8:
        raise ValueError('unique_complete_owner_joins')
    rows=[]
    for item in epoch['owners']:
        cid=item['candidate'];owner=item['owner'];plan=owner['signal_plan'];observed=prices[cid]
        entry=owner['entry_order']['time'];exits=owner.get('exit_orders') or [owner['exit_order']]
        finish=max(o['time'] for o in exits);start=entry//60000*60000;end=(finish//60000+1)*60000-1
        expected=['request','GET','https://fapi.binance.com/fapi/v1/markPriceKlines','--symbol',plan['symbol'],
                  '--interval','1m','--startTime',str(start),'--endTime',str(end),'--limit','100']
        if (observed['cli_arguments']!=expected or not observed['ok'] or observed['returncode']!=0
            or observed['symbol']!=plan['symbol'] or observed['entry_ms']!=entry or observed['exit_ms']!=finish
            or observed['start_ms']!=start or observed['end_ms']!=end):raise ValueError('exact_fixed_case_request')
        bars=validate(observed['bars'],start,end)
        if len(bars)>100:raise ValueError('fixed_resource_bound')
        history=owner.get('protection_history',[])+owner.get('verified_protection',[])
        stops={r['clientAlgoId']:r for r in history if r['clientAlgoId'].startswith('v4stop_')}
        targets={r['clientAlgoId']:r for r in history if r['clientAlgoId'].startswith('v4tp1_')}
        if len(stops)!=1 or len(targets)!=1:raise ValueError('unique_original_protection')
        sl=next(iter(stops.values()));tp=next(iter(targets.values()))
        if any(r['workingType']!='MARK_PRICE' for r in (sl,tp)):raise ValueError('original_trigger_basis_not_mark')
        for leg in history:
            prior=(stops if leg['clientAlgoId'].startswith('v4stop_') else targets if leg['clientAlgoId'].startswith('v4tp1_') else {}).get(leg['clientAlgoId'])
            if prior and any(leg.get(k)!=prior.get(k) for k in ('triggerPrice','workingType')):
                raise ValueError('original_protection_identity_conflict')
        stop,target=D(sl['triggerPrice']),D(tp['triggerPrice']);sign=D(1 if plan['side']=='long' else -1)
        reference=D(native[cid]['reference']);risk=sign*(reference-D(plan['stop_price']))
        if (plan['side'] not in ('long','short') or native[cid]['symbol']!=plan['symbol']
            or native[cid]['side']!=plan['side'] or D(native[cid]['original_stop'])!=D(plan['stop_price'])
            or abs(reference-(D(plan['target_price'])+2*D(plan['stop_price']))/3)>D('0.000000000001')):
            raise ValueError('source_price_geometry_identity')
        if not risk.is_finite() or risk<=0:raise ValueError('source_risk')
        closes={b[6]:b for b in bars if entry<b[6]<=finish}
        comparisons=[]
        for last in lasts[cid]['public_close_observations']:
            b=closes.get(last['close_time'])
            if b is None:raise ValueError('same_clock_mark_missing')
            last_price=D(last['public_close']);mark=D(str(b[4]))
            comparisons.append(dict(close_time=b[6],public_last=str(last_price),public_mark=str(mark),
                directional_mark_minus_last_source_r=str(sign*(mark-last_price)/risk),
                last_beyond_owned_original_stop=sign*(last_price-stop)<=0,
                mark_beyond_owned_original_stop=sign*(mark-stop)<=0))
        complete=[b for b in bars if b[0]>=entry and b[6]<=finish]
        touches=[]
        for b in complete:
            favorable=D(str(b[2] if sign>0 else b[3]));adverse=D(str(b[3] if sign>0 else b[2]))
            stop_hit=sign*(adverse-stop)<=0;target_hit=sign*(favorable-target)>=0
            if stop_hit or target_hit:
                touches.append(dict(open_time=b[0],close_time=b[6],stop=stop_hit,target=target_hit,
                                    order='AMBIGUOUS_BOTH_IN_MINUTE' if stop_hit and target_hit else 'STOP_REFERENCE' if stop_hit else 'TARGET_REFERENCE'))
        rows.append(dict(candidate=cid,symbol=plan['symbol'],side=plan['side'],outcome=item['canonical']['outcome'],
            evaluation_eligible=item['canonical']['evaluation_eligible'],actual_demo_net=item['canonical']['net_pnl_usdt'],
            owned_original_stop=str(stop),owned_original_target=str(target),source_risk=str(risk),
            mark_bars=len(bars),fully_held_minutes=len(complete),same_clock_comparisons=comparisons,
            same_clock_stop_disagreements=sum(r['last_beyond_owned_original_stop']!=r['mark_beyond_owned_original_stop'] for r in comparisons),
            last_only_stop_closes=sum(r['last_beyond_owned_original_stop'] and not r['mark_beyond_owned_original_stop'] for r in comparisons),
            mark_only_stop_closes=sum(r['mark_beyond_owned_original_stop'] and not r['last_beyond_owned_original_stop'] for r in comparisons),
            max_abs_same_clock_price_diff_source_r=str(max((abs(D(r['directional_mark_minus_last_source_r'])) for r in comparisons),default=D(0))),
            fully_held_reference_touches=touches,first_fully_held_reference_touch=touches[0] if touches else None,
            entry_and_exit_straddling_extrema_excluded=True,
            reference_touch_not_active_order_or_fill_simulation=True))
    return dict(rows=rows,owners=8,total_mark_bars=sum(r['mark_bars'] for r in rows),
                matched_5m_closes=sum(len(r['same_clock_comparisons']) for r in rows),
                stop_disagreement_closes=sum(r['same_clock_stop_disagreements'] for r in rows),
                cases_with_stop_disagreement=sum(r['same_clock_stop_disagreements']>0 for r in rows),
                actual_outcomes=dict(Counter(r['outcome'] for r in rows)),
                complete_fixed_epoch=True,no_executable_public_pnl_computed=True,
                no_entry_exit_or_working_type_change=True,source_economic_cure_established=False,
                analysis_exchange_requests=0,financial_writes=0,runtime_changes=0)


def main():
    parser=argparse.ArgumentParser()
    for name in ('epoch','observations','source-analysis','last-paths','output'):
        parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();raw=args.epoch.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=EPOCH_PIN:raise ValueError('epoch_pin')
    paths=dict(observations=args.observations,source_analysis=args.source_analysis,last_paths=args.last_paths)
    data={k:json.loads(p.read_bytes()) for k,p in paths.items()}
    result=analyze(json.loads(raw),**data)
    result['input_sha256']=dict(epoch=EPOCH_PIN,**{k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in paths.items()})
    with args.output.open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))


if __name__=='__main__':main()
