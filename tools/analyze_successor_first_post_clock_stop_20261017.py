"""One prospective post-repair failure trace, not a strategy-selection test."""
import argparse
import base64
from datetime import datetime
from decimal import Decimal as D
import gzip
import hashlib
import json
from pathlib import Path


def canonical(row):
    return json.dumps(row,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()


def decode_source(record):
    event=record['event']
    if hashlib.sha256(canonical(event)).hexdigest()!=record['pointer']['record_sha256']:
        raise ValueError('source_record_checksum')
    archive=event['aggressor_flow_evidence']
    raw=gzip.decompress(base64.b64decode(archive['gzip_base64'],validate=True))
    if len(raw)!=archive['raw_bytes'] or hashlib.sha256(raw).hexdigest()!=archive['raw_sha256']:
        raise ValueError('source_receipts_checksum')
    body=json.loads(raw)
    if body['work']['source']['source_evidence_id']!=archive['price_evidence_id']:
        raise ValueError('source_receipt_identity')
    bars=body['work']['source']['bars']
    if len(bars)!=24 or any(b['close_time']>event['close_time'] for b in bars):
        raise ValueError('closed_prefix_required')
    if any(b['open_time']-a['open_time']!=300000 for a,b in zip(bars,bars[1:])):
        raise ValueError('contiguous_prefix_required')
    if any(r['received_at_ms']>body['as_of_ms'] for r in body['work']['receipts']):
        raise ValueError('visible_receipts_required')
    return event,bars


def analyze(capture,original,followup):
    owner=capture['owner'];plan=owner['signal_plan'];binding=owner['binding']
    if capture['state']!='CLOSED' or plan['candidate_id']!='a42421aab970801f2c687961d29c90c16c4eea2998d8c7fe67105f419ebfd4d1':
        raise ValueError('fixed_closed_owner')
    event,bars=decode_source(original['source']);window=event['results']['long']
    if (plan['side']!='long' or event['symbol']!=plan['symbol'] or event['close_time']!=plan['close_time']
        or window['source_evidence_id']!=plan['source_evidence_id']):
        raise ValueError('original_source_owner_identity')
    t=plan['close_time'];decision=window['decision_time']
    base=[b for b in bars if b['close_time']<=decision][-12:]
    post=[b for b in bars if b['close_time']>decision]
    level=max(D(str(b['high'])) for b in base)
    cross=next(b for b in post if D(str(b['close']))>level)
    stop=min(D(str(b['low'])) for b in bars[-3:]);signal=D(str(bars[-1]['close']))
    if (cross['close_time']!=t or D(plan['frozen_breakout_level'])!=level or D(plan['stop_price'])!=stop
        or abs(D(plan['target_price'])-(signal+2*(signal-stop)))>D('1e-15')):
        raise ValueError('original_trigger_stop_target_contract')
    entry=owner['entry_order'];exit=owner['exit_order'];qty=D(entry['executedQty'])
    if (entry['status']!='FILLED' or exit['status']!='FILLED' or exit['reduceOnly'] is not True
        or exit['side']!='SELL' or D(exit['executedQty'])!=qty or not exit['clientOrderId'].startswith('v4stop_')
        or owner.get('execution_incident') or owner.get('external_closure')):
        raise ValueError('natural_conserved_original_stop_required')
    quote=binding['quote_clock'];claim=owner['submitted_at_ms']
    if quote['observed_at_ms']+quote['max_age_ms']!=quote['valid_until_ms'] or not quote['observed_at_ms']<=claim<=quote['valid_until_ms']:
        raise ValueError('claim_quote_lifetime')
    forward=[]
    for key,record in sorted(followup['public_followups'].items()):
        e,bs=decode_source(record)
        if e['symbol']!=plan['symbol'] or int(key)!=e['close_time'] or e['close_time'] not in (t+300000,t+600000):
            raise ValueError('forward_source_identity')
        forward.append(dict(close_time=e['close_time'],close=str(bs[-1]['close']),
                            low=str(bs[-1]['low']),high=str(bs[-1]['high']),
                            source_status=e['results']['long']['status']))
    if len(forward)!=2 or followup['missing_clocks']:
        raise ValueError('two_forward_records_required')
    ep=D(entry['avgPrice']);xp=D(exit['avgPrice']);risk=(ep-stop)*qty
    first_mark=next(iter(capture['recorded_mark_excursions'].values()))
    first_seen=int(datetime.fromisoformat(first_mark['first_seen_at']).timestamp()*1000)
    return dict(candidate=plan['candidate_id'],symbol=plan['symbol'],side=plan['side'],
        trigger_level=str(level),signal_last_close=str(signal),public_book_reference=plan['entry_reference'],
        actual_entry=str(ep),actual_exit=str(xp),quantity=str(qty),gross_cash=str((xp-ep)*qty),
        original_stop=str(stop),target=plan['target_price'],original_risk_cash=str(risk),
        actual_stop_fill_vs_trigger_cash=str((xp-stop)*qty),
        quote_age_at_claim_ms=claim-quote['observed_at_ms'],
        exchange_entry_age_from_quote_ms=entry['time']-quote['observed_at_ms'],
        exchange_entry_time_is_not_local_post_clock=True,
        close_to_fill_ms=entry['time']-t,holding_ms=exit['time']-entry['time'],
        first_mark_observation_delay_ms=first_seen-entry['time'],sampled_peak_r=first_mark['peak_r'],
        mark_sampling_is_not_tick_mfe=True,
        retained_prefix_first_open=str(bars[0]['open']),
        retained_prefix_open_to_signal_pct=str((signal/D(str(bars[0]['open']))-1)*100),
        prefix_is_not_unique_impulse_birth=True,source_regime=window['regime_context'],
        first_two_public_closes=forward,commission_and_canonical_net='NOT_CAPTURED_HERE',
        no_profit_lock_exit=True,early_source_invalidation_is_not_owned_exit_contract=True,
        hypothetical_early_exit_pnl='NOT_COMPUTED',single_case_not_strategy_effect=True,
        exchange_requests=0,runtime_changes=0,financial_writes=0)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--pack',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    raw={name:(args.pack/file).read_bytes() for name,file in
         [('capture','owner_capture.json'),('original','original_source.json'),('followup','followup.json')]}
    result=analyze(**{k:json.loads(v) for k,v in raw.items()})
    result['input_sha256']={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}
    with args.output.open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps(result,sort_keys=True))


if __name__=='__main__':main()
