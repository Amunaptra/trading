"""Verify an originally rejected plan and its price-only path, not a policy test."""
import argparse
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_latest_source_reset import archive_bars, canonical


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--folder',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    initial_name='successor_one_initial_hour_cross_20261013_v1.json'
    sources_name='successor_latest_closure_sources_20261013_v1.json'
    raw=(args.folder/initial_name).read_bytes();initial=json.loads(raw)
    sources_raw=(args.folder/sources_name).read_bytes();sources=json.loads(sources_raw)
    for row in initial['rows']:
        if hashlib.sha256(canonical(row['event'])).hexdigest()!=row['record_sha256']:
            raise ValueError('original_event_hash')
    event=initial['exact_first_hourly_cross']['event'];native=event['results']['short']
    if native['status']!='WAIT_GEOMETRY' or native['reason_codes']!=['insufficient_remaining_target_space']:
        raise ValueError('original_initial_reason_changed')
    source=next(r for r in sources['rows'] if r['cash']['symbol']=='ONEUSDT')
    prefix=archive_bars(source['original_input_archive'])
    early=archive_bars(event['aggressor_flow_evidence'])
    lookup={b['close_time']:b for b in prefix}
    overlap=[b for b in early if b['close_time'] in lookup]
    for bar in overlap:
        if any(D(str(bar[k]))!=D(str(lookup[bar['close_time']][k])) for k in ('open','high','low','close')):
            raise ValueError('original_prefix_price_disagreement')
    if native['signal_close_time'] not in lookup:raise ValueError('early_entry_reference_missing')
    later=[b for b in prefix if b['close_time']>native['signal_close_time']]
    previous=native['signal_close_time'];hit=None
    for bar in later:
        if bar['close_time']-previous!=300000:raise ValueError('post_signal_gap')
        previous=bar['close_time']
        tp=D(str(bar['low']))<=D(str(native['target_price']))
        sl=D(str(bar['high']))>=D(str(native['stop_price']))
        if tp or sl:
            if tp and sl:raise ValueError('first_touch_intrabar_order_unknown')
            if bar['open_time']<event['recorded_at_ms']:raise ValueError('preknowledge_touch_unknown')
            hit=dict(role='PUBLIC_PRICE_ONLY_NOT_FILL_OR_PORTFOLIO',outcome='TARGET' if tp else 'STOP',
                     close_time=bar['close_time'],minutes_after_signal=(bar['close_time']-native['signal_close_time'])//60000,
                     target=str(native['target_price']),stop=str(native['stop_price']),
                     fill_fees_or_trigger_execution_verified=False)
            break
    if hit is None:raise ValueError('retained_path_censored')
    result=dict(input_hashes={initial_name:hashlib.sha256(raw).hexdigest(),
        sources_name:hashlib.sha256(sources_raw).hexdigest()},
        original_events_verified=len(initial['rows']),original_rejection=native,
        original_market_admission=event['market_admission'],same_clock_original_overlap=len(overlap),
        reference_path_first_touch=hit,economic_cure_demonstrated=False,
        single_hindsight_case_not_threshold_calibration=True,market_requests=0,financial_writes=0)
    with args.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(dict(verified_events=len(initial['rows']),first_touch=hit)))


if __name__=='__main__':main()
