"""Frozen-source discovery audit, NOT a universe or execution backtest.

Replay every available closed price bar before each selected historical entry,
never just its latest hourly seed. Warm-start boundaries are dataset-limited.
Overlapping candidate windows are NOT independent trials or unique trades.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from tools.test_successor_event_range import module


def measure(row):
    at=row['pattern']['signal_close_time']
    if any(t<=at for t in row['conflicting_close_times']):raise ValueError('causal_price_conflict')
    bars=sorted((b for b in row['causal_pre_bars'] if b['close_time']<=at),key=lambda b:b['close_time'])
    if not bars or bars[-1]['close_time']!=at:raise ValueError('signal_missing')
    state=module.create(row['symbol']);recovered=state;crosses=[];formed=0
    for bar in bars:
        state=module.advance(state,bar,as_of_ms=bar['close_time'])
        recovered=module.advance(recovered,bar,as_of_ms=bar['close_time'])
        recovered=module.restore(module.checkpoint(recovered),as_of_ms=bar['close_time'])
        if recovered!=state:raise ValueError('restart_diverged')
        if state.event in ('TWO_SIDED_RANGE_FORMED_NOT_QUALIFIED_BASE','SEPARATE_POST_CROSS_RANGE_FORMED_NOT_QUALIFIED_BASE'):formed+=1
        if state.event=='FIRST_CLOSED_RANGE_CROSS_NOT_QUALIFIED_ENTRY':
            r=state.active
            crosses.append(dict(setup_id=r.setup_id,side=r.side,formed_at=r.formed_at,cross_at=r.first_cross,
                upper=r.upper.price,lower=r.lower.price,
                upper_confirmed_at=r.upper.confirmed_at,lower_confirmed_at=r.lower.confirmed_at))
    current=state.active
    return dict(candidate=row['candidate'],symbol=row['symbol'],original_side=row['side'],signal_close_time=at,
        current_event=state.event,formed_range_count=formed,observed_crosses=crosses,
        current_range=module.asdict(current) if current else None,
        current_cross_side_matches_original=(current.side==row['side']) if current and current.first_cross is not None else None,
        current_cross_age_bars=(at-current.first_cross)//module.FIVE if current and current.first_cross is not None else None,
        cross_at_original_signal=state.event=='FIRST_CLOSED_RANGE_CROSS_NOT_QUALIFIED_ENTRY',
        same_side_cross_at_original_signal=state.event=='FIRST_CLOSED_RANGE_CROSS_NOT_QUALIFIED_ENTRY' and current.side==row['side'],
        source_first_close=bars[0]['close_time'],source_bar_count=len(bars),restart_equivalent=True,
        source_scope='SELECTED_CANDIDATE_PRICE_PREFIX_NOT_FULL_UNIVERSE_OR_FIRST_KNOWN_RECEIPTS')


def analyze(source):
    rows=[];unknown=[]
    for row in source['rows']:
        try:rows.append(measure(row))
        except (KeyError,TypeError,ValueError) as exc:unknown.append(dict(candidate=row.get('candidate'),reason=str(exc)))
    return dict(rows=rows,unavailable=unknown,comparables=len(rows),current_events=dict(Counter(r['current_event'] for r in rows)),
        same_side_first_cross_at_original_signal=sum(r['same_side_cross_at_original_signal'] for r in rows),
        old_cross_at_entry=sum(r['current_event']=='CONTINUING_OLD_RANGE_CROSS' for r in rows),
        old_cross_opposite_original_side=sum(r['current_event']=='CONTINUING_OLD_RANGE_CROSS' and r['current_cross_side_matches_original'] is False for r in rows),
        version=module.VERSION,discovery_source_sha256=hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest(),
        scope='SELECTED_PRICE_PREFIX_STRUCTURE_DISCOVERY_NOT_PNL_OR_UNIVERSE_BACKTEST',
        outcome_labels_used=False,threshold_search=False,financial_writes=0,exchange_requests=0,
        runtime_authority='NONE',execution_authority='NONE',economic_validation=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('immutable_new_output_required')
    raw=args.source.read_bytes()
    if len(raw)>32*1024**2:raise ValueError('cold_input_bound')
    result=analyze(json.loads(raw));result['source_sha256']=hashlib.sha256(raw).hexdigest()
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))
