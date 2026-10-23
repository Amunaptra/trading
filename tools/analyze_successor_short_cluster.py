"""Seven selected actual stops + existing Public breadth; forensic, not a rule."""
import argparse
import base64
from collections import defaultdict,Counter
from datetime import datetime,timezone
from decimal import Decimal as D
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median


def ms(value):return int(datetime.fromisoformat(value).timestamp()*1000)


def breadth(items,at=None):
    visible=[r['receipt'] for r in items if at is None or r['receipt']['received_at_ms']<=at]
    if len({r['symbol'] for r in visible})!=len(visible):raise ValueError('duplicate_market_symbol')
    returns=[(D(r['close'])-D(r['open']))/D(r['open'])*10000 for r in visible]
    btc=next((r for r in visible if r['symbol']=='BTCUSDT'),None)
    return dict(observed_symbols=len(visible),known_at_cutoff=at,
        up=sum(x>0 for x in returns),down=sum(x<0 for x in returns),unchanged=sum(x==0 for x in returns),
        median_bar_return_bp=str(median(returns)) if returns else None,
        btc_bar_return_bp=str((D(btc['close'])-D(btc['open']))/D(btc['open'])*10000) if btc else None,
        clock_role='RETROSPECTIVE_PUBLIC_CLOSED_BAR' if at is None else 'RECEIPT_VISIBLE_BY_ORIGINAL_SOURCE_ASOF',
        actual_global_context_consumed_by_native_verified=False)


def pressure(bars):
    if not bars or any(b['quality']!='OK' for b in bars):return dict(state='UNKNOWN',aligned_short_fraction=None)
    quote=sum((D(b['values']['quote_volume']) for b in bars),D(0))
    if quote<=0:return dict(state='NO_RECORDED_TRADES',aligned_short_fraction=None)
    aligned=-sum((D(b['values']['signed_quote_delta']) for b in bars),D(0))/quote
    return dict(state='MEASURED',aligned_short_fraction=str(aligned),
        alignment='ALIGNED' if aligned>0 else 'OPPOSED' if aligned<0 else 'BALANCED')


def analyze(source):
    if source['expected']!=7 or source['matched']!=7 or source['missing']:raise ValueError('whole_selected_cluster')
    if len(source['sources'])!=7:raise ValueError('source_count')
    by_clock=defaultdict(list)
    for r in source['receipts']:
        b=r['receipt']
        if b['close_time']-b['open_time']!=299999 or b['received_at_ms']<=b['close_time']:
            raise ValueError('public_closed_clock')
        by_clock[b['close_time']].append(r)
    market=[]
    for clock,items in sorted(by_clock.items()):
        market.append(dict(close_time=clock,utc=datetime.fromtimestamp(clock/1000,timezone.utc).isoformat(),**breadth(items)))
    sets=[{r['receipt']['symbol'] for r in rs} for rs in by_clock.values()]
    rows=[]
    for s in source['sources']:
        cash,signal,native=s['cash'],s['signal'],s['original_native_result']
        if cash['side']!='short' or cash['outcome']!='stop':raise ValueError('fixed_selected_cluster_changed')
        if (signal['symbol'],signal['close_time'],signal['source_evidence_id'])!=(cash['symbol'],native['signal_close_time'],s['original_input_archive']['price_evidence_id']):
            raise ValueError('source_clock_identity')
        archive=s['original_input_archive'];raw=gzip.decompress(base64.b64decode(archive['gzip_base64'],validate=True))
        if len(raw)!=archive['raw_bytes'] or hashlib.sha256(raw).hexdigest()!=archive['raw_sha256']:raise ValueError('original_input_seal')
        body=json.loads(raw);bars=body['work']['source']['bars'];at=body['as_of_ms']
        if bars[-1]['close_time']!=signal['close_time'] or not at<=s['recorded_at_ms']<=ms(cash['opened_at']):
            raise ValueError('source_availability')
        own=by_clock[signal['close_time']]
        crossing=native['first_breakout_close_time']
        flow=s['flow_evidence']['bars']
        end=ms(cash['closed_at'])
        overlapping=[r['receipt'] for rs in by_clock.values() for r in rs if r['receipt']['symbol']==cash['symbol']
            and r['receipt']['open_time']<=end<=r['receipt']['close_time']]
        if len(overlapping)!=1:raise ValueError('one_exit_overlap_public_bar_required')
        exitbar=overlapping[0]
        rows.append(dict(candidate=cash['successor_candidate_id'],symbol=cash['symbol'],net=cash['net_pnl_usdt'],
            source_close=signal['close_time'],source_asof=at,source_to_entry_ms=ms(cash['opened_at'])-signal['close_time'],
            route=native['route'],same_native_hour_cross_age_minutes=(signal['close_time']-crossing)//60000,
            native_regime_context=native['regime_context'],original_source_reference=native['signal_reference'],
            joined_signal_reference=signal['entry_reference'],native_level=native['frozen_breakout_level'],
            native_stop=native['stop_price'],native_extension_r=native['entry_extension_r'],
            last5m_pressure=pressure(flow[-1:]),three5m_pressure=pressure(flow[-3:]),
            market_at_source=breadth(own,at),public_exit_overlap_bar=exitbar,
            public_exit_overlap_return_bp=str((D(exitbar['close'])-D(exitbar['open']))/D(exitbar['open'])*10000),
            public_bar_closes_after_private_exit=exitbar['close_time']>end,
            exact_demo_mark_stop_trigger_path_verified=False))
    return dict(scope='POSTHOC_SEVEN_SHORT_STOP_CLUSTER_NOT_PREDICTIVE_SAMPLE',actual_stops=7,
        net=str(sum((D(r['net']) for r in rows),D(0))),rows=rows,market_blocks=market,
        market_clock_count=len(by_clock),stable_observed_receipt_symbol_set=all(s==sets[0] for s in sets),
        observed_receipt_symbols=len(set.union(*sets)),expected_universe_asof_reconstructed=False,
        route_counts=dict(Counter(r['route'] for r in rows)),
        source_directions_or_new_filters_changed=False,economic_cure=False,financial_writes=0,request_count=0,
        full_archive_forward_chain_verified=source['full_forward_chain_verified'],selected_record_hashes_verified=source['selected_records_hash_verified'],
        market_bounce_proves_software_error=False)


def main():
    p=argparse.ArgumentParser()
    for name in ('source','output'):p.add_argument('--'+name,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('immutable_output_exists')
    raw=a.source.read_bytes();r=analyze(json.loads(raw))
    r['source_sha256']=hashlib.sha256(raw).hexdigest();r['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8',newline='\n') as f:json.dump(r,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in r.items() if k not in ('rows','market_blocks')}))
    print(json.dumps(r['market_blocks']))


if __name__=='__main__':main()
