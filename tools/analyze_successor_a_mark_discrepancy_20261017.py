"""A-only same-clock Mark comparison before the first recorded PL replacement."""
import argparse
from datetime import datetime
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path

from tools.collect_successor_same_clock_public import validate
from tools.analyze_successor_post_clock_sources_20261017 import EPOCH_PIN
from tools.successor_entry_cash_identity import verify as verify_cash


def analyze(epoch,public,demo):
    if (public['state']!='COMPLETE' or public['cohort_sha256']!=EPOCH_PIN or len(public['rows'])!=8
        or not demo['ok'] or demo['http_status']!=200 or demo['symbol']!='AUSDT'
        or demo['market_environment']!='binance_futures_demo' or demo['price_type']!='MARK_PRICE'
        or demo['logical_get_calls']!=1 or demo['signed_requests']!=0):raise ValueError('declared_A_mark_transport_required')
    owners=[r for r in epoch['owners'] if r['canonical']['symbol']=='AUSDT']
    if len(owners)!=1 or owners[0]['candidate']!=demo['candidate']:raise ValueError('unique_A_owner')
    item=owners[0];owner=item['owner'];prior=next(r for r in public['rows'] if r['candidate']==item['candidate'])
    entry=owner['entry_order']['time'];finish=max(r['time'] for r in owner.get('exit_orders') or [owner['exit_order']])
    start=entry//60000*60000;end=(finish//60000+1)*60000-1
    if demo['start_ms']!=start or demo['end_ms']!=end or prior['start_ms']!=start or prior['end_ms']!=end:
        raise ValueError('same_owned_clock_window')
    public_bars=validate(prior['bars'],start,end);demo_bars=validate(demo['bars'],start,end)
    history=owner['protection_history']
    original=[r for r in history if r['clientAlgoId'].startswith('v4stop_')]
    pl=[r for r in history if r['clientAlgoId'].startswith('v4pl_')]
    if len(original)!=1 or not pl:raise ValueError('original_stop_and_first_pl_required')
    if original[0]['workingType']!='MARK_PRICE':raise ValueError('actual_mark_trigger_required')
    sl=D(original[0]['triggerPrice']);armed_at=original[0]['createTime'];first_pl=min(r['createTime'] for r in pl)
    if not entry<=armed_at<first_pl<finish:raise ValueError('recorded_protection_clock')
    pair=[]
    for pub,dem in zip(public_bars,demo_bars):
        if (pub[0],pub[6])!=(dem[0],dem[6]):raise ValueError('same_clock_pair')
        complete_before_pl=pub[0]>=max(entry,armed_at) and pub[6]<first_pl
        pair.append(dict(open_time=pub[0],close_time=pub[6],public_mark_low=str(pub[3]),
                         demo_mark_low=str(dem[3]),public_mark_close=str(pub[4]),demo_mark_close=str(dem[4]),
                         equal_ohlc=all(D(str(pub[k]))==D(str(dem[k])) for k in range(1,5)),
                         wholly_after_entry_and_arm_before_first_recorded_pl=complete_before_pl,
                         public_low_at_or_below_sl=D(str(pub[3]))<=sl,
                         demo_low_at_or_below_sl=D(str(dem[3]))<=sl))
    eligible=[r for r in pair if r['wholly_after_entry_and_arm_before_first_recorded_pl']]
    pubtouch=[r for r in eligible if r['public_low_at_or_below_sl']]
    demtouch=[r for r in eligible if r['demo_low_at_or_below_sl']]
    envelope_min=min(D(str(b[3])) for b in demo_bars)
    peak=item['recorded_mark_excursion'];mae_ms=int(datetime.fromisoformat(peak['mae_at']).timestamp()*1000)
    mae_bar=next((b for b in demo_bars if b[0]<=mae_ms<=b[6]),None)
    cash=verify_cash(item['canonical'],owner['entry_order'])
    implied_mark=D(cash['cash_vwap'])+D(str(peak['mae_pnl_usdt']))/D(cash['quantity'])
    sample_consistent=mae_bar is not None and D(str(mae_bar[3]))<=implied_mark<=D(str(mae_bar[2]))
    return dict(candidate=item['candidate'],symbol='AUSDT',actual_demo_outcome=item['canonical']['outcome'],
                actual_demo_net=item['canonical']['net_pnl_usdt'],owned_original_stop=str(sl),
                source_original_stop=owner['original_stop_price'],entry_time_ms=entry,stop_create_ms=armed_at,
                first_recorded_pl_create_ms=first_pl,exit_time_ms=finish,paired_minutes=len(pair),
                equal_ohlc_minutes=sum(r['equal_ohlc'] for r in pair),
                differing_ohlc_minutes=sum(not r['equal_ohlc'] for r in pair),
                complete_pre_first_pl_minutes=len(eligible),public_pre_first_pl_stop_touch_minutes=len(pubtouch),
                demo_pre_first_pl_stop_touch_minutes=len(demtouch),first_public_stop_reference_touch=pubtouch[0] if pubtouch else None,
                first_demo_stop_reference_touch=demtouch[0] if demtouch else None,minute_pairs=pair,
                whole_window_overinclusive_demo_mark_min=str(envelope_min),
                whole_window_history_min_above_owned_initial_stop=envelope_min>sl,
                overinclusive_envelope_rules_out_only_recorded_history_contact_not_internal_ticks=True,
                sampled_mae_implied_mark=str(implied_mark),sampled_mae_at_ms=mae_ms,
                sampled_mae_consistent_with_demo_history=sample_consistent,
                before_first_recorded_pl_is_not_authenticated_continuous_armed_proof=True,
                historical_mark_is_not_authenticated_exchange_tick_trace=True,
                missed_demo_stop_established=False,public_executable_pnl_not_computed=True,
                single_known_case_not_strategy_qualification=True,analysis_exchange_requests=0,
                financial_writes=0,runtime_changes=0)


def main():
    parser=argparse.ArgumentParser()
    for name in ('epoch','public','demo','output'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();paths={k:getattr(args,k) for k in ('epoch','public','demo')}
    raw={k:p.read_bytes() for k,p in paths.items()}
    if hashlib.sha256(raw['epoch']).hexdigest()!=EPOCH_PIN:raise ValueError('epoch_pin')
    result=analyze(**{k:json.loads(v) for k,v in raw.items()})
    result['input_sha256']={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}
    with args.output.open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='minute_pairs'}))


if __name__=='__main__':main()
