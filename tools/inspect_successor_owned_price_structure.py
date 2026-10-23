"""Explain the owner prerequisite for ALL twelve original control trades."""
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from tools.replay_successor_six_clock_price_owners import decode,context_projection
from research_lab.cpc_successor_v1 import price_hierarchy_owner_v3 as owner


def inspect(source,controls):
    if controls['measured']!=12:raise ValueError('whole_original_control_cohort')
    expected={(r['symbol'],r['side'],r['source_close']):r for r in controls['rows']}
    if len(expected)!=12:raise ValueError('duplicate_control_identity')
    states={};last={};outputs=[];symbols={r['symbol'] for r in controls['rows']}
    for row in sorted(source['rows'],key=lambda r:(r['close_time'],r['symbol'])):
        symbol=row['symbol']
        if symbol not in symbols:continue
        at,receipts=decode(row);clock,_=context_projection(row)
        state=owner.refresh_context(states[symbol],clock,as_of_ms=at) if symbol in states else owner.create(symbol,context_close=clock,as_of_ms=at)
        fresh=[r for r in receipts if symbol not in last or r['close_time']>last[symbol]]
        for bar in fresh:state=owner.consume(state,bar,as_of_ms=at).owner
        states[symbol]=state;last[symbol]=row['close_time']
        for side in ('long','short'):
            key=(symbol,side,row['close_time'])
            if key not in expected:continue
            native=row['results'][side];parent=getattr(state.price.parent,side)
            child=getattr(state.price,side+'_child')
            if native['status']!='ENTRY_WINDOW_OBSERVED':raise ValueError('original_entry_control')
            active=parent is not None and parent.failed_at is None
            outputs.append(dict(symbol=symbol,side=side,source_close=row['close_time'],candidate=expected[key]['candidate'],
                original_outcome=expected[key]['outcome'],parent_active=active,
                parent=asdict(parent) if parent else None,child=asdict(child) if child else None,
                retained_turns=[asdict(t) for t in state.price.parent.turns],
                original_native_level=native['frozen_breakout_level'],entry=native['signal_reference'],
                original_native_stop=native['stop_price'],recent_prices=[asdict(b) for b in state.price.parent.recent],
                parent_requirement_passes=active,earlier_prefix_unknown=True,
                parent_requirement_is_research_policy_not_universal_price_fact=True))
    if len(outputs)!=12:raise ValueError('missing_control_price_state')
    return dict(rows=outputs,controls=12,financial_writes=0,exchange_requests=0,economic_validation=False,
        runtime_authority='NONE')


def main():
    p=argparse.ArgumentParser()
    for name in ('source','controls','output'):p.add_argument('--'+name,type=Path,required=True)
    args=p.parse_args();raw=args.source.read_bytes();control_raw=args.controls.read_bytes()
    out=inspect(json.loads(raw),json.loads(control_raw))
    out['source_sha256']=hashlib.sha256(raw).hexdigest();out['controls_sha256']=hashlib.sha256(control_raw).hexdigest()
    out['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open('x',encoding='utf-8') as f:json.dump(out,f,sort_keys=True,indent=2)
    print(json.dumps([dict(symbol=r['symbol'],outcome=r['original_outcome'],active=r['parent_active'],
        failed_at=r['parent']['failed_at'] if r['parent'] else None) for r in out['rows']]))


if __name__=='__main__':main()
