"""Original seed replay + post-entry horizon; restart equivalence, NOT backtest."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from research_lab.cpc_successor_v1.setup_owner_v3 import (create_owner,consume_bar,
    refresh_context,checkpoint,restore_checkpoint,owner_evidence)


def replay(row):
    pattern=row['pattern'];decision=pattern['decision_time'];signal=pattern['signal_close_time']
    pre=row['causal_pre_bars']
    if any(t<=signal for t in row['conflicting_close_times']):raise ValueError('causal_price_conflict')
    seed=[b for b in pre if b['close_time']<=decision][-12:]
    if len(seed)!=12 or seed[-1]['close_time']!=decision:raise ValueError('original_seed_missing')
    plain=restarted=create_owner(row['symbol'],row['side'],seed,context_close=decision,as_of_ms=decision)
    bars={b['close_time']:b for b in pre if b['close_time']>decision}
    for b in row.get('public_post_bars',[]):
        if b['close_time']<=decision:continue
        if b['close_time'] in bars and any(float(b[k])!=float(bars[b['close_time']][k]) for k in ('open','high','low','close')):
            raise ValueError('post_overlap_price_conflict')
        bars[b['close_time']]=b
    identity=plain.state.setup_id;signal_evidence=None;refreshes=0;steps=0
    # Each bar is consumed at its close; later bars never change signal evidence.
    for at,bar in sorted(bars.items()):
        if at in row['conflicting_close_times']:raise ValueError('post_price_conflict')
        current_context=((at+1)//3600000)*3600000-1
        if current_context>plain.context_close:
            plain=refresh_context(plain,current_context,as_of_ms=at)
            restarted=refresh_context(restarted,current_context,as_of_ms=at);refreshes+=1
        plain=consume_bar(plain,bar,as_of_ms=at)
        restarted=consume_bar(restarted,bar,as_of_ms=at)
        restarted=restore_checkpoint(json.loads(json.dumps(checkpoint(restarted))),as_of_ms=at)
        if plain!=restarted:raise ValueError('restart_replay_diverged')
        if plain.state.setup_id!=identity:raise ValueError('context_reseeded_identity')
        steps+=1
        if at==signal:signal_evidence=owner_evidence(plain)
    if signal_evidence is None:raise ValueError('signal_bar_missing')
    return dict(candidate=row['candidate'],symbol=row['symbol'],side=row['side'],outcome=row['outcome'],
        signal_evidence=signal_evidence,final_evidence=owner_evidence(plain),
        replayed_bars=steps,context_refreshes=refreshes,restart_equivalent=True,
        fixed_original_seed_identity=True,historical_net=row['net'])


def analyze(source):
    rows=[];unknown=[]
    for row in source['rows']:
        try:rows.append(replay(row))
        except (ValueError,KeyError,TypeError) as exc:unknown.append(dict(candidate=row.get('candidate'),reason=str(exc)))
    return dict(schema_version='CPCSuccessorSetupOwnerReplayV3-research',rows=rows,unavailable=unknown,
        comparable=len(rows),replayed_bars=sum(r['replayed_bars'] for r in rows),
        crossed_contexts=sum(r['context_refreshes'] for r in rows),
        candidates_with_context_refresh=sum(r['context_refreshes']>0 for r in rows),
        signal_phases=dict(Counter(r['signal_evidence']['setup_lifecycle']['phase'] for r in rows)),
        interpretation='ORIGINAL_SEED_STATE_RECOVERY_NOT_NEW_SEED_DISCOVERY_OR_TRADING_BACKTEST',
        price_scope='ARCHIVED_PUBLIC_5M_NOT_AUTHENTICATED_EXCHANGE_FILLS',
        replacement_scope='NO_NEW_SEED_REPLACEMENT_IN_THIS_REPLAY',
        runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
        economic_validation=False,exchange_requests=0,financial_writes=0)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if args.output.exists():raise ValueError('new_artifact_required')
    raw=args.source.read_bytes()
    if len(raw)>32*1024**2:raise ValueError('cold_input_bound')
    result=analyze(json.loads(raw));result['source_sha256']=hashlib.sha256(raw).hexdigest()
    result['owner_source_sha256']=hashlib.sha256((Path(__file__).resolve().parents[1]/
        'research_lab/cpc_successor_v1/setup_owner_v3.py').read_bytes()).hexdigest()
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows',)}))


if __name__=='__main__':main()
