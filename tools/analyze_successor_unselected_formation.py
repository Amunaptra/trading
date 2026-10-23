"""Read-only bounded all-symbol receipt snapshot formation audit.

No candidate shortlist, outcome fitting, execution/PnL simulator or market IO.
Warm-start price-owned discovery at each snapshot's first known bar. This cannot
authenticate structures older than that window, or supply historical books.
"""
import argparse
from collections import Counter
import hashlib
import importlib
import json
from pathlib import Path
from statistics import median
from tools.test_successor_event_range import module as discovery
from tools.test_successor_geometry_owner_chain import name
from research_lab.cpc_successor_v1.five_minute_source_v2 import visible_public_bars
from research_lab.cpc_successor_v1.history_checkpoint_v2 import read_checkpoint
economics=importlib.import_module(name+'.formation_economics_v3')


def policy_digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def analyze(value,*,include_state=False):
    events=[];unknown=[];volume=Counter();origins=Counter();current=Counter();end_states={}
    for symbol,receipts in sorted(value['histories'].items()):
        try:
            ordered=sorted(receipts,key=lambda r:r['close_time'])
            state=discovery.create(symbol)
            for i,row in enumerate(ordered):
                prefix=ordered[:i+1];at=row['received_at_ms']
                source=visible_public_bars(prefix,symbol=symbol,as_of_ms=at,max_close_delay_ms=15000)
                if row.get('receipt_origin') not in ('LIVE_WS_CLOSED_EVENT','REST_BOOTSTRAP_OBSERVED_NOW_NOT_HISTORICAL_RECEIPT'):
                    raise ValueError('source_origin_unknown')
                origins[row['receipt_origin']]+=1;volume[row.get('volume_quality','ABSENT')]+=1
                state=discovery.advance(state,source['bars'][-1],as_of_ms=row['close_time'])
                state=discovery.restore(discovery.checkpoint(state),as_of_ms=row['close_time'])
                if state.event!='FIRST_CLOSED_RANGE_CROSS_NOT_QUALIFIED_ENTRY':continue
                features=economics.measure(state.active,prefix,as_of_ms=at)
                path=economics.followup(state.active,economics.Bar.parse(row),ordered[i+1:])
                events.append(dict(symbol=symbol,source_receipt_origin=row['receipt_origin'],
                    contemporaneous_ws_event=row['receipt_origin']=='LIVE_WS_CLOSED_EVENT',
                    source_evidence_id=source['source_evidence_id'],features=features,followup=path))
                if include_state:
                    events[-1].update(signal_receipt=dict(row),entry_owner=discovery.checkpoint(state))
            current[state.event]+=1
            if include_state:end_states[symbol]=discovery.checkpoint(state)
        except (ValueError,KeyError,TypeError) as exc:unknown.append(dict(symbol=symbol,reason=str(exc)))
    metrics=('formation_tr_over_prior','signal_tr_over_formation','signal_extension_over_range',
        'signal_favorable_close_location','signal_adverse_wick_fraction','signal_volume_over_formation')
    result=dict(schema_version='CPCSuccessorUnselectedFormationAuditV3',events=events,unavailable=unknown,
        source_saved_at_ms=value['saved_at_ms'],symbols=len(value['histories']),retained_bars=value['retained_bars'],
        scanned_receipts=sum(volume.values()),source_origins=dict(origins),volume_quality=dict(volume),
        current_price_states=dict(current),discovered_first_crosses=len(events),
        discovery_version=discovery.VERSION,economics_version=economics.VERSION,
        discovery_source_sha256=hashlib.sha256(Path(discovery.__file__).read_bytes()).hexdigest(),
        economics_source_sha256=hashlib.sha256(Path(economics.__file__).read_bytes()).hexdigest(),
        complete_formation_volume_events=sum(e['features']['formation_volume']['quality']=='COMPLETE' for e in events),
        metric_medians={k:median(v) if (v:=[e['features'][k] for e in events if e['features'][k] is not None]) else None for k in metrics},
        followup_observed_events=sum(e['followup']['observed_followup_bars']>0 for e in events),
        entry_decision_or_orders_produced=0,exchange_requests=0,financial_writes=0,threshold_search=False,
        scope='ALL_CHECKPOINT_SYMBOLS_BOUNDED_OBSERVED_WINDOW_NOT_LONG_TERM_STRATEGY_BACKTEST',
        runtime_authority='NONE',execution_authority='NONE',economic_validation=False)
    if include_state:result['end_states']=end_states
    return result


def load_source(checkpoint,contracts):
    raw=checkpoint.read_bytes()
    if len(raw)>32*1024**2:raise ValueError('checkpoint_bound')
    parsed=json.loads(raw)
    def contract(filename):
        path=contracts/filename
        if path.stat().st_size>1024**2:raise ValueError('contract_bound')
        return json.loads(path.read_text(encoding='utf-8-sig'))
    membership=contract('cpc_successor_coverage_membership_full_universe.json')
    feed=contract('cpc_successor_coverage_feed_v2.json');entry=contract('cpc_successor_entry_window_v2.json')
    value=read_checkpoint(checkpoint,as_of_ms=parsed['saved_at_ms'],
        membership_sha256=membership['membership_sha256'],entry_policy_sha256=policy_digest(entry),
        feed_policy_sha256=policy_digest(feed),retained_bars=24)
    if set(value['histories'])-set(membership['symbols']):raise ValueError('checkpoint_nonmember_symbol')
    hashes=dict(membership=value['membership_sha256'],feed=value['feed_policy_sha256'],entry=value['entry_policy_sha256'])
    return value,hashlib.sha256(raw).hexdigest(),hashes


def main():
    p=argparse.ArgumentParser();p.add_argument('checkpoint',type=Path);p.add_argument('contracts',type=Path);p.add_argument('output',type=Path)
    args=p.parse_args()
    if args.output.exists():raise ValueError('new_immutable_output_required')
    value,source_sha,hashes=load_source(args.checkpoint,args.contracts)
    report=analyze(value);report['checkpoint_sha256']=source_sha
    report['live_contract_hashes']=hashes
    args.output.write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='events'}))

if __name__=='__main__':main()
