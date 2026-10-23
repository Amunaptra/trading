"""Whole frozen population, continuous causal price replay; no order authority."""
import argparse
import base64
from collections import Counter
from decimal import Decimal
import gzip
import hashlib
import io
import json
from pathlib import Path
import tempfile
from research_lab.cpc_successor_v1.price_owner_reference_store_v3 import PriceReferenceStore
from research_lab.cpc_successor_v1.price_owned_entry_planner_v3 import plan
from research_lab.cpc_successor_v1.setup_lifecycle_v3 import Bar


def price_signature(raw):
    Bar.parse(raw)
    return tuple(Decimal(str(raw[k])) for k in ('open','high','low','close'))


def context_projection(row):
    # This is only a closed-hour timestamp for the price owner's carrier.
    # It does not manufacture missing 1h/4h market context or confidence.
    clock=((row['close_time']+1)//3600000)*3600000-1
    return clock,{side:'decision_time' in row['results'][side] for side in ('long','short')}


def decode(row):
    archive=row['archive']
    with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(archive['gzip_base64'],validate=True))) as f:
        raw=f.read(262145)
    if (len(raw)>262144 or len(raw)!=archive['raw_bytes']
            or hashlib.sha256(raw).hexdigest()!=archive['raw_sha256']):
        raise ValueError('original_archive_integrity')
    body=json.loads(raw);at=body['as_of_ms'];work=body['work'];receipts=work['receipts']
    if (not row['evaluated_at_ms']<=at<=row['recorded_at_ms'] or work['symbol']!=row['symbol']
            or len(receipts)!=24 or receipts[-1]['close_time']!=row['close_time']):
        raise ValueError('original_archive_identity_or_clock')
    previous=None
    for receipt in receipts:
        price_signature(receipt)
        if (receipt['symbol']!=row['symbol'] or receipt['closed'] is not True
                or receipt['timeframe']!='5m' or receipt['market_environment']!='binance_usdm_public'
                or not receipt['close_time']<receipt['received_at_ms']<=at):
            raise ValueError('unclosed_foreign_or_future_receipt')
        if previous is not None and receipt['close_time']-previous!=300000:
            raise ValueError('within_prefix_price_gap')
        previous=receipt['close_time']
    bars=work['source']['bars']
    if len(bars)!=24 or any(a['close_time']!=b['close_time'] or price_signature(a)!=price_signature(b)
            for a,b in zip(bars,receipts)):
        raise ValueError('source_receipt_price_difference')
    return at,receipts


def replay(source,policy,contexts=None):
    from tools.successor_original_context_index import OriginalContextIndex
    context_index=OriginalContextIndex(contexts) if contexts is not None else None
    if (source['matched_pairs']!=3132 or source['missing_pairs'] or len(source['rows'])!=3132
            or source['archives_present']!=3132):raise ValueError('whole_original_population')
    identities={(r['symbol'],r['close_time']) for r in source['rows']}
    symbols={s for s,t in identities};clocks={t for s,t in identities}
    if len(identities)!=3132 or len(symbols)!=522 or len(clocks)!=6:
        raise ValueError('duplicate_or_partial_population')
    if identities!={(s,t) for s in symbols for t in clocks}:raise ValueError('cross_population_missing')
    outputs=[];prices={};last={};failures={};overlaps=0;recovered=0;consumed=0
    with tempfile.TemporaryDirectory() as folder:
        store=PriceReferenceStore(Path(folder)/'owners.sqlite3')
        for row in sorted(source['rows'],key=lambda r:(r['close_time'],r['symbol'])):
            symbol=row['symbol'];close=row['close_time']
            try:
                if symbol in failures:raise ValueError('prior_symbol_integrity_failure:'+failures[symbol])
                at,receipts=decode(row)
                observed=prices.setdefault(symbol,{})
                # Validate overlaps before mutating the owner; never prefer the
                # later revision silently or use future prices for an old close.
                for receipt in receipts:
                    key=receipt['close_time'];signature=price_signature(receipt)
                    if key in observed:
                        overlaps+=1
                        if observed[key]!=signature:raise ValueError('overlapping_closed_price_conflict')
                fresh=[r for r in receipts if symbol not in last or r['close_time']>last[symbol]]
                if not fresh or symbol in last and fresh[0]['close_time']!=last[symbol]+300000:
                    raise ValueError('between_snapshot_price_gap')
                context,context_available=context_projection(row)
                previous=store.load(symbol,as_of_ms=at) if symbol in last else None
                refs=[r for r in row['results'].values() if 'frozen_breakout_level' in r]
                if context_index is not None:
                    refs=context_index.references(symbol,context,at)+refs
                update=store.apply_batch([dict(symbol=symbol,as_of_ms=at,context_close=context,references=refs)])[0]
                if update['new_events'] or previous is not None and previous.price!=update['owner'].price:
                    raise ValueError('context_refresh_reseeded_price')
                items=[dict(symbol=symbol,as_of_ms=at,bar=r,
                    emit_new_events=r['close_time']==close) for r in fresh]
                updates=store.apply_batch(items)
                state=updates[-1]['owner']
                if PriceReferenceStore(store.path).load(symbol,as_of_ms=at)!=state:
                    raise ValueError('restart_state_different')
                recovered+=len(fresh)-1 if symbol in last else 0
                consumed+=len(fresh);last[symbol]=close
                observed.update((r['close_time'],price_signature(r)) for r in receipts)
                for side in ('long','short'):
                    native=row['results'][side];pivot=native.get('barrier_evidence')
                    barriers=[pivot] if pivot else []
                    inventory_quality='ONLY_ORIGINAL_SELECTED_PIVOT'
                    if context_index is not None:
                        barriers,inventory_quality=context_index.barriers(symbol,side,context,at,native)
                    proposal=plan(store,symbol=symbol,side=side,as_of_ms=at,policy=policy,
                        confirmed_barriers=barriers)
                    outputs.append(dict(symbol=symbol,side=side,close_time=close,
                        native_status=native['status'],native_reasons=native.get('reason_codes',[]),
                        price_owned_proposal=proposal,original_context_inventory_complete=False,
                        context_inventory_quality=inventory_quality,
                        supplied_original_context_pivots=len(barriers),
                        original_hour_context_available=context_available[side],
                        context_clock_role='PRICE_OWNER_CARRIER_NOT_INVENTED_1H_FEATURES',
                        historical_original_current_receipt_projection=True))
            except (ValueError,KeyError,TypeError) as exc:
                failures.setdefault(symbol,str(exc))
                for side in ('long','short'):
                    outputs.append(dict(symbol=symbol,side=side,close_time=close,
                        native_status=row['results'][side]['status'],
                        price_owned_proposal=dict(status='UNAVAILABLE',reason=str(exc),eligible_for_execution=False,
                            runtime_authority='NONE',execution_authority='NONE')))
    if len(outputs)!=6264:raise ValueError('all_side_outputs_required')
    counts={side:dict(Counter(r['price_owned_proposal']['status'] for r in outputs if r['side']==side))
        for side in ('long','short')}
    # Scope check: a proposal can coexist with the old universe/liquidity veto.
    # It must not be described as market admitted.
    proposed=[r for r in outputs if r['price_owned_proposal']['status']=='PRICE_OWNED_GEOMETRY_PROPOSAL_NOT_MARKET_ADMITTED']
    return dict(rows=outputs,pattern_pairs=3132,side_arms=6264,symbols=522,clocks=sorted(clocks),
        status_counts=counts,integrity_failures=failures,overlapping_prices_checked=overlaps,
        unique_price_bars_consumed=consumed,between_snapshot_bars_recovered=recovered,
        proposals_by_original_status=dict(Counter(r['native_status'] for r in proposed)),
        price_history_before_first_prefix_unknown=True,full_original_context_inventory_available=False,
        full_original_market_admission_available=False,economic_validation=False,
        original_missing_hour_context_pairs=sum('decision_time' not in r['results']['long'] for r in source['rows']),
        original_context_join_requested=context_index is not None,
        context_inventory_quality_counts=dict(Counter(r.get('context_inventory_quality','INTEGRITY_FAILURE') for r in outputs)),
        financial_writes=0,exchange_requests=0,runtime_authority='NONE',temporary_sqlite_only=True,
        thresholds_optimized=False,source_clocks_selected_retrospectively=True)


def main():
    parser=argparse.ArgumentParser()
    for name in ('source','policy','output'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--contexts',type=Path)
    args=parser.parse_args();raw=args.source.read_bytes();policy_raw=args.policy.read_bytes()
    if args.output.exists():raise ValueError('immutable_output')
    context_raw=args.contexts.read_bytes() if args.contexts else None
    result=replay(json.loads(raw),json.loads(policy_raw),json.loads(context_raw) if context_raw else None)
    if context_raw:result['contexts_sha256']=hashlib.sha256(context_raw).hexdigest()
    result['source_sha256']=hashlib.sha256(raw).hexdigest()
    result['policy_sha256']=hashlib.sha256(policy_raw).hexdigest()
    result['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))


if __name__=='__main__':main()
