"""Frozen known-case ownership regression; not economic source admission."""
import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
from research_lab.cpc_successor_v1 import price_hierarchy_owner_v3 as owner
from research_lab.cpc_successor_v1 import setup_hierarchy_v3 as hierarchy
from tools.analyze_successor_latest_source_reset import archive_bars

SOURCE='0f5d9fb9bb1907e684eb172faae473a80dde01c4b05471dd76eb8defba7b6ab5'


def analyze(source):
    rows=sorted((r for r in source['rows'] if r['cash']['symbol']=='ONEUSDT'),
                key=lambda r:r['signal']['close_time'])
    if len(rows)!=2:raise ValueError('frozen_two_entries_required')
    plain=hierarchy.create('ONEUSDT');persisted=None;seen={};states=[];events=[]
    max_checkpoint_bytes=0;context_refreshes=0;duplicate_new_events=0
    for row in rows:
        for raw in archive_bars(row['original_input_archive']):
            at=raw['close_time'];context=((at+1)//3600000)*3600000-1
            if at in seen:
                if any(seen[at][k]!=raw[k] for k in ('open','high','low','close')):
                    raise ValueError('original_price_overlap_conflict')
                continue
            seen[at]=raw
            if persisted is None:persisted=owner.create('ONEUSDT',context_close=context,as_of_ms=at)
            before=persisted.price
            refreshed=owner.refresh_context(persisted,context,as_of_ms=at)
            if refreshed.price is not before:raise ValueError('context_changed_price_state')
            context_refreshes+=int(refreshed.context_close!=persisted.context_close);persisted=refreshed
            plain=hierarchy.advance(plain,raw,as_of_ms=at)
            transition=owner.consume(persisted,raw,as_of_ms=at);persisted=transition.owner
            expected=replace(plain,parent=replace(plain.parent,recent=plain.parent.recent[-5:]))
            if expected!=persisted.price or plain.events!=transition.new_events:
                raise ValueError('hierarchy_rule_or_event_divergence')
            checkpoint=owner.checkpoint(persisted);max_checkpoint_bytes=max(max_checkpoint_bytes,
                len(json.dumps(checkpoint).encode()))
            recovered=owner.restore(json.loads(json.dumps(checkpoint)),as_of_ms=at)
            if recovered!=persisted:raise ValueError('restart_changed_owner')
            duplicate=owner.consume(recovered,raw,as_of_ms=at)
            duplicate_new_events+=len(duplicate.new_events)
            if duplicate.new_events or duplicate.owner is not recovered:raise ValueError('duplicate_reemitted_birth')
            persisted=recovered;events.extend(transition.new_events)
        if persisted.price.parent.recent[-1].close_time!=row['signal']['close_time']:
            raise ValueError('entry_prefix_end')
        states.append(dict(candidate=row['candidate'],original_opened_at=row['cash']['opened_at'],
                           original_outcome=row['cash']['outcome'],owner_evidence=owner.evidence(persisted,'short')))
    if len(seen)!=40 or states[0]['owner_evidence']['hierarchy']['parent']['leg']['identity'] != states[1][
            'owner_evidence']['hierarchy']['parent']['leg']['identity']:
        raise ValueError('known_continuous_parent_changed')
    return dict(states=states,events=events,prices_consumed=len(seen),context_refreshes=context_refreshes,
                checkpoints_restored=len(seen),duplicate_new_events=duplicate_new_events,
                max_retained_bars=5,max_checkpoint_bytes=max_checkpoint_bytes,
                original_hierarchy_all_steps_exact_after_declared_five_bar_pruning=True,
                context_clock_role='CLOSED_CLOCK_REGRESSION_NOT_CAPTURED_REGIME_EVIDENCE',
                replay_clock_role='CLOSED_PRICE_PROJECTION_NOT_ACTUAL_RECEIPT_OR_TRADE_BACKTEST',
                financial_changes=0,new_market_requests=0,economic_validation=False,
                runtime_authority='NONE',execution_authority='NONE')


def main():
    parser=argparse.ArgumentParser()
    for name in ('source','contract','output'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();raw=args.source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=SOURCE:raise ValueError('frozen_source_pin')
    result=analyze(json.loads(raw));result.update(source_sha256=SOURCE,
        contract_sha256=hashlib.sha256(args.contract.read_bytes()).hexdigest(),
        module_sha256=hashlib.sha256(Path(owner.__file__).read_bytes()).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with args.output.open('x',encoding='utf-8',newline='\n') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k not in ('states','events')}))


if __name__=='__main__':main()
