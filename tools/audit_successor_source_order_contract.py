"""Cold actual-source-to-order contract audit, not economic model selection."""
import argparse
import base64
from collections import Counter
from decimal import Decimal as D
import gzip
import hashlib
import json
from pathlib import Path
from tools.analyze_successor_eleven_sources import measure
from tools.analyze_successor_latest_cash_execution import inspect

POLICY_SHA='5567657975b32079730088fe1fa197fbf97dc74dbddfcf65c546d59c75a8362c'


def terminal_entry(entry):
    quantity=D(entry['executedQty']);original=D(entry['origQty'])
    if not quantity.is_finite() or not original.is_finite() or not 0<quantity<=original:
        raise ValueError('entry_execution_quantity')
    partial=(entry['status']=='EXPIRED' and entry['timeInForce']=='IOC' and quantity<original)
    if not (entry['status']=='FILLED' and quantity==original) and not partial:
        raise ValueError('entry_execution_not_terminal_filled_or_partial_ioc')
    return partial


def price_contract(source, policy):
    # Existing verifier checks archived hashes, 24 original receipts and clocks.
    measure(source)
    native=source['original_native_result'];side=source['cash']['side'];sign=1 if side=='long' else -1
    archive=source['original_pattern_event']['aggressor_flow_evidence']
    body=json.loads(gzip.decompress(base64.b64decode(archive['gzip_base64'],validate=True)))
    bars=sorted(body['work']['source']['bars'],key=lambda r:r['close_time'])
    decision=native['decision_time'];base=[r for r in bars if r['close_time']<=decision][-policy['base_bars']:]
    post=[r for r in bars if decision<r['close_time']<=decision+policy['max_post_decision_bars']*300000]
    if len(base)!=policy['base_bars'] or not post:raise ValueError('source_price_prefix_missing')
    used=base+post
    if any(b['close_time']-a['close_time']!=300000 for a,b in zip(used,used[1:])):raise ValueError('source_price_gap')
    level=max(float(r['high']) for r in base) if sign>0 else min(float(r['low']) for r in base)
    cross=next((i for i,r in enumerate(post) if sign*(float(r['close'])-level)>0),None)
    if cross is None:raise ValueError('entry_without_closed_cross')
    first=post[cross]
    if any(sign*(float(r['close'])-level)<=0 for r in post[cross+1:]):raise ValueError('entry_after_invalidating_close')
    candidate=first;route='CLOSED_5M_BREAKOUT'
    if cross!=len(post)-1:
        reclaim=[r for r in post[cross+1:] if
                 (float(r['low'])<=level if sign>0 else float(r['high'])>=level)
                 and sign*(float(r['close'])-level)>0 and sign*(float(r['close'])-float(r['open']))>0]
        if not reclaim or reclaim[-1]['close_time']!=post[-1]['close_time']:raise ValueError('entry_without_current_reclaim')
        candidate=reclaim[-1];route='CLOSED_5M_RETEST_RECLAIM'
    index=used.index(candidate);stopbars=used[index-policy['stop_structure_bars']+1:index+1]
    if len(stopbars)!=policy['stop_structure_bars']:raise ValueError('stop_prefix_missing')
    stop=min(float(r['low']) for r in stopbars) if sign>0 else max(float(r['high']) for r in stopbars)
    entry=float(candidate['close']);risk=sign*(entry-stop)
    expected=dict(frozen_breakout_level=level,stop_price=stop,signal_reference=entry,risk_distance=risk,
                  target_price=entry+sign*policy['gross_target_r']*risk,
                  signal_close_time=candidate['close_time'],first_breakout_close_time=first['close_time'],route=route)
    if risk<=0:raise ValueError('nonpositive_recomputed_risk')
    mismatches=[key for key,value in expected.items() if native.get(key)!=value]
    if mismatches:raise ValueError('price_contract_mismatch:'+','.join(mismatches))
    if native['status']!='ENTRY_WINDOW_OBSERVED':raise ValueError('nonentry_source_order')
    return dict(route=route,source_clock=candidate['close_time'],price_contract_exact=True,
                full_hourly_context_inventory_recomputed=False)


def audit(source,snapshot,review,policy):
    if source['expected']!=63 or source['matched']!=63 or source['missing'] or len(source['rows'])!=63:
        raise ValueError('complete_frozen_63_required')
    reviewed={r['candidate']:r for r in review['rows']}
    if len(reviewed)!=63 or len({r['candidate'] for r in source['rows']})!=63:raise ValueError('unique_complete_population')
    cash={r['successor_candidate_id']:r for r in snapshot['new_rows']};rows=[]
    for item in source['rows']:
        cid=item['candidate'];owner=snapshot['new_owners'][cid];errors=[];facts={}
        try:
            if item['cash']!=cash[cid] or item['signal']!=owner['intent']['successor_signal_plan']:raise ValueError('source_owner_cash_identity')
            facts=price_contract(item,policy)
            if inspect(cash[cid],owner)!=reviewed[cid]:raise ValueError('cash_owner_review_identity')
            original=owner['intent']['source_plan'];signal=item['signal'];entry=owner['entry_order']
            if any(D(str(original[k]))!=D(signal[v]) for k,v in [('initial_stop','stop_price'),('stop','stop_price'),('tp1','target_price')]):
                raise ValueError('intent_fixed_geometry_changed')
            if not signal['prepared_at_ms']<=owner['reserved_at_ms']<=owner['submitted_at_ms']<=signal['expires_at_ms']:
                raise ValueError('submit_outside_original_window')
            if not (entry['symbol']==cash[cid]['symbol'] and entry['side']==('BUY' if cash[cid]['side']=='long' else 'SELL')
                    and entry['positionSide']=='BOTH' and entry['reduceOnly'] is False):
                raise ValueError('entry_execution_side_or_owner')
            facts['terminal_partial_ioc_fill']=terminal_entry(entry)
        except (ValueError,KeyError,TypeError,ArithmeticError) as exc:errors.append(str(exc))
        rows.append(dict(candidate=cid,symbol=item['cash']['symbol'],side=item['cash']['side'],outcome=item['cash']['outcome'],
                         net=str(item['cash']['net_pnl_usdt']),contract_errors=errors,**facts))
    return dict(rows=rows,count=63,outcomes=dict(Counter(r['outcome'] for r in rows)),
                errors=sum(bool(r['contract_errors']) for r in rows),
                source_to_fill_public_demo_price_equality_required=False,
                full_hourly_context_inventory_recomputed=False,
                whole_birth_cohort_or_independent_sample=False,
                economic_repair_proved=False,runtime_authority='NONE',exchange_requests=0,financial_writes=0)


def main():
    parser=argparse.ArgumentParser()
    for name in ('source','snapshot','review','policy','output'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();raw={k:getattr(args,k).read_bytes() for k in ('source','snapshot','review','policy')}
    if args.source.suffix=='.gz':raw['source']=gzip.decompress(raw['source'])
    if hashlib.sha256(raw['policy']).hexdigest()!=POLICY_SHA:raise ValueError('original_policy_pin')
    source,snapshot,review,policy=(json.loads(raw[k]) for k in ('source','snapshot','review','policy'))
    if review['input_sha256']['current']!=hashlib.sha256(raw['snapshot']).hexdigest():raise ValueError('snapshot_parent_hash')
    if source['inputs'].get(args.snapshot.name)!=hashlib.sha256(raw['snapshot']).hexdigest() or source['inputs'].get(args.review.name)!=hashlib.sha256(raw['review']).hexdigest():raise ValueError('original_source_parents')
    result=audit(source,snapshot,review,policy)
    result['input_sha256']={k:hashlib.sha256(v).hexdigest() for k,v in raw.items()}
    result['source_input_hash_basis']='JSON_CONTENT_AFTER_OPTIONAL_GZIP'
    result['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))


if __name__=='__main__':main()
