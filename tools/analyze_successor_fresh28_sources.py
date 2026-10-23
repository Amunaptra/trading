"""Original28 pre-entry contracts; no new signal, fitted gate or future feature."""
import base64
from collections import Counter
from decimal import Decimal as D
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_cash_contract_20261016')


def analyze(source,snapshot,review,policy,expected=28):
    from tools.audit_successor_source_order_contract import price_contract,terminal_entry
    from tools.analyze_successor_eleven_sources import measure
    if type(expected) is not int or not 1 <= expected <= 256:
        raise ValueError('bounded_expected_count_required')
    if source['expected']!=expected or source['matched']!=expected or source['missing'] or len(source['rows'])!=expected:
        raise ValueError('complete28_source_required' if expected == 28 else 'complete_frozen_source_required')
    ids={r['candidate'] for r in source['rows']}
    if len(ids)!=expected or ids!={r['candidate'] for r in review['rows']}:
        raise ValueError('whole28_membership' if expected == 28 else 'whole_frozen_membership')
    cash={r['successor_candidate_id']:r for r in snapshot['new_rows']}
    rows=[]
    for item in source['rows']:
        cid=item['candidate'];owner=snapshot['new_owners'][cid];signal=owner['intent']['successor_signal_plan']
        if item['cash']!=cash[cid] or item['signal']!=signal:
            raise ValueError('original_source_owner_identity')
        proof=price_contract(item,policy);facts=measure(item)
        original=owner['intent']['source_plan']
        if any(D(str(original[k]))!=D(signal[v]) for k,v in [('initial_stop','stop_price'),('stop','stop_price'),('tp1','target_price')]):
            raise ValueError('intent_geometry_changed')
        if not signal['prepared_at_ms']<=owner['reserved_at_ms']<=owner['submitted_at_ms']<=signal['expires_at_ms']:
            raise ValueError('original_submission_window')
        entry=owner['entry_order']
        if (entry['symbol']!=cash[cid]['symbol'] or entry['side']!=('BUY' if cash[cid]['side']=='long' else 'SELL')
                or entry['positionSide']!='BOTH' or entry['reduceOnly'] is not False):
            raise ValueError('entry_owner_side')
        proof['terminal_partial_ioc']=terminal_entry(entry)
        native=item['original_native_result'];shape=facts['shape']
        body=json.loads(gzip.decompress(base64.b64decode(item['original_pattern_event']['aggressor_flow_evidence']['gzip_base64'],validate=True)))
        last=sorted(body['work']['source']['bars'],key=lambda b:b['close_time'])[-1]
        receipt=max(body['work']['receipts'],key=lambda b:b['close_time'])
        row=dict(candidate=cid,symbol=cash[cid]['symbol'],side=cash[cid]['side'],outcome=cash[cid]['outcome'],
                 net=str(cash[cid]['net_pnl_usdt']),contract=proof,original_source_facts=facts,
                 original_signal_bar=last,original_signal_receipt=receipt,
                 direction_body=shape['directional_body_label'],
                 signal_close_ms=signal['close_time'],source_asof_ms=body['as_of_ms'],
                 source_recorded_ms=item['original_pattern_event']['recorded_at_ms'],
                 prepared_ms=signal['prepared_at_ms'],submitted_ms=owner['submitted_at_ms'],
                 entry_fill_ms=entry['updateTime'],source_regime_context=native.get('regime_context'),
                 source_regime_role=native.get('regime_role'),
                 actual_entry=str(cash[cid]['entry_price']),frozen_level=signal['frozen_breakout_level'],
                 reference=signal['entry_reference'],stop=signal['stop_price'],target=signal['target_price'])
        rows.append(row)
    groups={}
    for outcome in ('stop','profit_lock','tp1'):
        chosen=[r for r in rows if r['outcome']==outcome]
        groups[outcome]=dict(n=len(chosen),routes=dict(Counter(r['contract']['route'] for r in chosen)),
                            body_labels=dict(Counter(r['direction_body'] for r in chosen)),
                            directional_flow_positive=sum(D(r['original_source_facts']['three_bar_directional_quote_fraction'])>0
                                for r in chosen if r['original_source_facts']['three_bar_directional_quote_fraction'] is not None),
                            directional_flow_unknown=sum(r['original_source_facts']['three_bar_directional_quote_fraction'] is None for r in chosen))
    return dict(rows=rows,groups=groups,count=expected,price_contract_errors=0,original_input_receipts_checked=expected*24,
                current_hourly_context_recomputed=False,threshold_search=False,trade_filter_created=False,
                source_qualification=False,original_causal_archive_only=True,runtime_changes=0,financial_writes=0,exchange_requests=0)


def main():
    sys.path.insert(0,str(ROOT))
    import tools
    tools.__path__=[str(STAGE/'tools'),'/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
    import research_lab.cpc_successor_v1 as research
    research.__path__=['/tmp/successor_impulse_origin_20261010/research_lab/cpc_successor_v1',*research.__path__]
    inputs=dict(source=STAGE/'successor_fresh28_sources_20261016_complete_v1.json',
                snapshot=Path('/tmp/successor_impulse_origin_20261010/successor_current_loss_delta_20261016T1350_v1.json'),
                review=STAGE/'successor_fresh_closure_attribution_20261016T1350_v2.json',
                policy=ROOT/'research_lab/config/cpc_successor_entry_window_v2.json')
    raw={k:p.read_bytes() for k,p in inputs.items()};data={k:json.loads(v) for k,v in raw.items()}
    sha=lambda b:hashlib.sha256(b).hexdigest()
    if sha(raw['policy'])!='5567657975b32079730088fe1fa197fbf97dc74dbddfcf65c546d59c75a8362c':
        raise ValueError('original_policy_pin')
    if data['source']['snapshot_sha256']!=sha(raw['snapshot']) or data['source']['review_sha256']!=sha(raw['review']):
        raise ValueError('source_parent_identity')
    result=analyze(data['source'],data['snapshot'],data['review'],data['policy'])
    result['input_sha256']={k:sha(v) for k,v in raw.items()}
    result['implementation_sha256']=sha(Path(__file__).read_bytes())
    output=STAGE/'successor_fresh28_original_source_review_20261016_v1.json'
    with output.open('x') as out:
        json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))


if __name__=='__main__':
    main()
