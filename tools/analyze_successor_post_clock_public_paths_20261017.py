"""Separate PUBLIC realized price evidence from actual Demo management/PnL."""
import argparse
import base64
from collections import Counter
from decimal import Decimal as D
import gzip
import hashlib
import json
from pathlib import Path

from tools.analyze_successor_first_post_clock_stop_20261017 import decode_source
from tools.analyze_successor_post_clock_sources_20261017 import EPOCH_PIN, analyze as source_analysis
from research_lab.cpc_successor_v1.aggressor_flow_observations_v2 import replay_work_archive


def held_bar_slices(bars, entry_ms, exit_ms):
    closes = [b for b in bars if entry_ms < b['close_time'] <= exit_ms]
    complete = [b for b in closes if b['open_time'] >= entry_ms]
    return closes, complete


def analyze(epoch, originals, paths,*,expected_count=8,input_pin=EPOCH_PIN):
    original_analysis = source_analysis(epoch, originals,expected_count=expected_count,input_pin=input_pin)
    if paths['input_sha256'] != input_pin or len(paths['owners']) != expected_count:
        raise ValueError('complete_forward_epoch')
    forwards = {r['candidate']:r for r in paths['owners']}
    if len(forwards) != expected_count: raise ValueError('duplicate_forward_owner')
    sources = {r['candidate']:r for r in originals['owners']}
    native = {r['candidate']:r for r in original_analysis['rows']}
    result = []
    for item in epoch['owners']:
        cid = item['candidate']; owner = item['owner']; plan = owner['signal_plan']
        original_event, original_bars = decode_source(sources[cid]['source'])
        followup = forwards[cid]
        exit_ms = max(o['time'] for o in owner.get('exit_orders', [owner['exit_order']]))
        entry_ms = owner['entry_order']['time']; expected_close = ((exit_ms+1+299999)//300000)*300000-1
        if followup.get('observation_state') == 'NO_PRE_EXIT_CLOSED_5M':
            first_close=(entry_ms//300000+1)*300000-1
            if first_close <= entry_ms:first_close+=300000
            if first_close<=exit_ms or followup['exit_time_ms']!=exit_ms or followup.get('source') is not None:
                raise ValueError('invalid_no_closed_bar_censoring')
            result.append(dict(candidate=cid,symbol=plan['symbol'],side=plan['side'],
                outcome=item['canonical']['outcome'],evaluation_eligible=item['canonical']['evaluation_eligible'],
                actual_demo_net=item['canonical']['net_pnl_usdt'],entry_time_ms=entry_ms,exit_time_ms=exit_ms,
                observation_state='NO_PRE_EXIT_CLOSED_5M',public_close_observations=[],
                public_base_reentry_at_closed_close=None,public_original_stop_breached_at_closed_close=None,
                public_original_target_breached_at_closed_close=None,complete_held_bars_count=0,
                public_fully_held_bar_favorable_extreme_r=None,public_fully_held_bar_adverse_extreme_r=None,
                entry_straddling_bar_extrema_not_used=True,exit_straddling_bar_extrema_not_used=True,
                public_last_price_not_demo_mark=True,hypothetical_exit_pnl_not_computed=True))
            continue
        event, bars = decode_source(followup['source'])
        replay_work_archive(event['aggressor_flow_evidence'])
        if (event['symbol'] != plan['symbol'] or event['close_time'] != expected_close
            or followup['exit_time_ms'] != exit_ms or bars[-1]['close_time'] != expected_close):
            raise ValueError('forward_identity_clock')
        for candidate in (original_event, event):
            raw = gzip.decompress(base64.b64decode(candidate['aggressor_flow_evidence']['gzip_base64']))
            if json.loads(raw)['work']['source']['market_environment'] != 'binance_usdm_public':
                raise ValueError('public_last_price_required')
        original_map = {b['close_time']:b for b in original_bars}
        overlap = [b for b in bars if b['close_time'] in original_map]
        if not overlap or plan['close_time'] not in {b['close_time'] for b in overlap}:
            raise ValueError('original_price_overlap_required')
        for b in overlap:
            if any(D(str(b[k])) != D(str(original_map[b['close_time']][k])) for k in ('open','high','low','close')):
                raise ValueError('historical_price_revision')
        closed_while_held, fully_held = held_bar_slices(bars,entry_ms,exit_ms)
        expected = list(range(plan['close_time']+300000, (exit_ms+1)//300000*300000, 300000))
        if [b['close_time'] for b in closed_while_held] != expected:
            raise ValueError('complete_pre_exit_closes')
        sign = D(1 if plan['side']=='long' else -1)
        source_price = D(native[cid]['reference']); stop = D(plan['stop_price'])
        target = D(plan['target_price']); level = D(plan['frozen_breakout_level'])
        risk = sign*(source_price-stop)
        close_rows = [dict(close_time=b['close_time'], public_close=str(b['close']),
                           source_price_return_r=str(sign*(D(str(b['close']))-source_price)/risk),
                           back_inside_frozen_base=sign*(D(str(b['close']))-level)<=0,
                           close_beyond_original_stop=sign*(D(str(b['close']))-stop)<=0,
                           close_beyond_original_target=sign*(D(str(b['close']))-target)>=0)
                      for b in closed_while_held]
        row = dict(candidate=cid,symbol=plan['symbol'],side=plan['side'],outcome=item['canonical']['outcome'],
                   evaluation_eligible=item['canonical']['evaluation_eligible'],actual_demo_net=item['canonical']['net_pnl_usdt'],
                   entry_time_ms=entry_ms,exit_time_ms=exit_ms,public_close_observations=close_rows,
                   public_base_reentry_at_closed_close=any(r['back_inside_frozen_base'] for r in close_rows),
                   public_original_stop_breached_at_closed_close=any(r['close_beyond_original_stop'] for r in close_rows),
                   public_original_target_breached_at_closed_close=any(r['close_beyond_original_target'] for r in close_rows),
                   original_overlap_bars=len(overlap),complete_held_bars_count=len(fully_held),
                   public_fully_held_bar_favorable_extreme_r=(str(max(sign*(D(str(b['high' if sign>0 else 'low']))-source_price)/risk for b in fully_held)) if fully_held else None),
                   public_fully_held_bar_adverse_extreme_r=(str(min(sign*(D(str(b['low' if sign>0 else 'high']))-source_price)/risk for b in fully_held)) if fully_held else None),
                   entry_straddling_bar_extrema_not_used=True,exit_straddling_bar_extrema_not_used=True,
                   public_last_price_not_demo_mark=True,hypothetical_exit_pnl_not_computed=True)
        result.append(row)
    groups = {}
    for label, rows in [('actual_demo_stop',[r for r in result if r['outcome']=='stop']),
                        ('actual_demo_positive_close',[r for r in result if r['outcome']!='stop'])]:
        groups[label] = dict(count=len(rows),public_closed_base_reentry=sum(r['public_base_reentry_at_closed_close'] is True for r in rows),
                             public_closed_stop_breach=sum(r['public_original_stop_breached_at_closed_close'] is True for r in rows),
                             public_closed_target_breach=sum(r['public_original_target_breached_at_closed_close'] is True for r in rows),
                             no_pre_exit_closed_5m=sum(r.get('observation_state')=='NO_PRE_EXIT_CLOSED_5M' for r in rows))
    return dict(rows=result,groups=groups,all_eight_retained=expected_count==8,all_expected_owners_retained=True,price_closes_are_not_executable_fills=True,
                no_new_exit_rule_qualified=True,interval_censoring_preserved=True,exchange_requests=0,
                runtime_changes=0,financial_writes=0)


def main():
    parser = argparse.ArgumentParser()
    for name in ('epoch','sources','paths','output'): parser.add_argument('--'+name,type=Path,required=True)
    args = parser.parse_args(); raw = args.epoch.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=EPOCH_PIN: raise ValueError('epoch_pin')
    originals = args.sources.read_bytes(); paths = args.paths.read_bytes()
    result = analyze(json.loads(raw),json.loads(originals),json.loads(paths))
    result.update(epoch_sha256=EPOCH_PIN,sources_sha256=hashlib.sha256(originals).hexdigest(),paths_sha256=hashlib.sha256(paths).hexdigest())
    with args.output.open('x') as stream: json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))


if __name__=='__main__': main()
