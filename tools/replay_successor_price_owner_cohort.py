"""All522 frozen observed histories: bounded ownership/restart, not economics."""
import argparse
from collections import Counter
from dataclasses import replace
import hashlib
import json
from pathlib import Path
from research_lab.cpc_successor_v1 import price_hierarchy_owner_v3 as owner
from research_lab.cpc_successor_v1 import setup_hierarchy_v3 as hierarchy

ARCHIVE='a4d35e7f12be630e4c9c41488937fa766179944be8effdf192b3be50c157b433'


def analyze(archive):
    if archive['unavailable'] or len(archive['histories'])!=522:raise ValueError('frozen_all522_required')
    rows=[];events=Counter();steps=0;maximum=0;contexts=0
    for symbol,history in sorted(archive['histories'].items()):
        if not history:raise ValueError('empty_frozen_history')
        original=hierarchy.create(symbol);persisted=None;changes=0;symbol_events=Counter()
        for raw in history:
            at=raw['received_at_ms'];close=raw['close_time']
            if type(at) is not int or not close<at<=archive['saved_at_ms']:raise ValueError('original_receipt_clock')
            context=(at//3600000)*3600000-1
            if persisted is None:persisted=owner.create(symbol,context_close=context,as_of_ms=at)
            elif context<persisted.context_close:
                raise ValueError('original_receipt_context_rewind:'+symbol)
            before=persisted.price;previous_context=persisted.context_close
            persisted=owner.refresh_context(persisted,context,as_of_ms=at)
            if before is not persisted.price:raise ValueError('context_changed_price')
            changes+=int(previous_context!=context)
            original=hierarchy.advance(original,raw,as_of_ms=at)
            transition=owner.consume(persisted,raw,as_of_ms=at);persisted=transition.owner
            expected=replace(original,parent=replace(original.parent,recent=original.parent.recent[-5:]))
            if persisted.price!=expected or transition.new_events!=original.events:
                raise ValueError('original_hierarchy_mismatch:'+symbol)
            saved=owner.checkpoint(persisted);maximum=max(maximum,len(json.dumps(saved).encode()))
            recovered=owner.restore(json.loads(json.dumps(saved)),as_of_ms=at)
            if recovered!=persisted:raise ValueError('restart_mismatch:'+symbol)
            if owner.consume(recovered,raw,as_of_ms=at).new_events:raise ValueError('duplicate_birth:'+symbol)
            persisted=recovered;steps+=1;symbol_events.update(e['kind'] for e in transition.new_events)
        events.update(symbol_events);contexts+=changes
        rows.append(dict(symbol=symbol,prices=len(history),context_refreshes=changes,
            event_counts=dict(symbol_events),final_checkpoint=owner.checkpoint(persisted),
            original_all_steps_exact=True,all_bar_restarts_exact=True,duplicate_new_events=0))
    if steps!=45414:raise ValueError('frozen_45414_receipts_required')
    return dict(rows=rows,symbols=len(rows),prices=steps,context_refreshes=contexts,event_counts=dict(events),
        max_checkpoint_bytes=maximum,retained_price_bar_limit=5,all_rows_available=True,
        phase_age_or_outcome_filter_added=False,economic_validation=False,financial_changes=0,
        market_requests=0,live_deployment=False,
        receipt_role='ORIGINAL_RECEIPT_CLOCK_PRICE_REPLAY_NOT_FULL_LIVE_EVENT_ORDER_OR_EXECUTION')


def main():
    parser=argparse.ArgumentParser()
    for key in ('archive','contract','output'):parser.add_argument('--'+key,type=Path,required=True)
    args=parser.parse_args()
    if args.archive.stat().st_size>64*1024**2:raise ValueError('cold_archive_bound')
    raw=args.archive.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=ARCHIVE:raise ValueError('sealed_archive_pin')
    result=analyze(json.loads(raw));result.update(archive_sha256=ARCHIVE,
        contract_sha256=hashlib.sha256(args.contract.read_bytes()).hexdigest(),
        module_sha256=hashlib.sha256(Path(owner.__file__).read_bytes()).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with args.output.open('x',encoding='utf-8',newline='\n') as stream:json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))


if __name__=='__main__':main()
