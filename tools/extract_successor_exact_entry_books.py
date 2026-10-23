"""Frozen plan-ID join to actual archived Public books; no network or gates."""
import argparse
from collections import defaultdict
from datetime import datetime,timezone
from decimal import Decimal as D
import hashlib,json
from pathlib import Path
from tools.read_successor_committed_window import scan


def sha(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()).hexdigest()


def book_features(depth,side):
    if side not in ('long','short'):raise ValueError('side_invalid')
    sign=D(1 if side=='long' else -1)
    parsed={}
    for key in ('bids','asks'):
        rows=[(D(str(p)),D(str(q))) for p,q in depth[key]]
        if not 1<=len(rows)<=20 or any(not p.is_finite() or not q.is_finite() or p<=0 or q<=0 for p,q in rows):
            raise ValueError('invalid_book')
        prices=[p for p,q in rows]
        if prices!=sorted(set(prices),reverse=key=='bids'):raise ValueError('book_order_invalid')
        parsed[key]=rows
    bid,bq=parsed['bids'][0];ask,aq=parsed['asks'][0]
    if bid>=ask:raise ValueError('book_crossed')
    bid_total=sum((p*q for p,q in parsed['bids']),D(0))
    ask_total=sum((p*q for p,q in parsed['asks']),D(0))
    bid_near=sum((p*q for p,q in parsed['bids'] if p>=bid*D('.999')),D(0))
    ask_near=sum((p*q for p,q in parsed['asks'] if p<=ask*D('1.001')),D(0))
    mid=(bid+ask)/2;micro=(ask*bq+bid*aq)/(bq+aq)
    return dict(directional_visible_level_imbalance=str(sign*(bid_total-ask_total)/(bid_total+ask_total)),
        directional_10bps_imbalance=str(sign*(bid_near-ask_near)/(bid_near+ask_near)),
        directional_microprice_position=str(sign*(micro-mid)/(ask-bid)),
        bid_levels=len(parsed['bids']),ask_levels=len(parsed['asks']),
        bid_10bps_notional=str(bid_near),ask_10bps_notional=str(ask_near),
        observation_contract='SINGLE_BOOK_STOCK_NOT_TRADE_FLOW_OR_PERSISTENCE_PROOF')


def attach(plan,events):
    matches=[]
    for event in events:
        r=event['result'];join=r.get('joins',{}).get(plan['side'],{})
        if join.get('evidence_id')==plan['join_evidence_id']:matches.append(r)
    if not matches:raise ValueError('exact_join_missing')
    variants={sha(r) for r in matches}
    if len(variants)!=1:raise ValueError('exact_join_conflicting')
    r=matches[0];joined=r['joins'][plan['side']];cost=joined['cost'];market=r['market']
    if r['symbol']!=plan['symbol'] or r['close_time']!=plan['close_time'] or joined['status']!='ENTRY_MARKET_WINDOW_OBSERVED':
        raise ValueError('join_identity_invalid')
    if cost['symbol']!=plan['symbol'] or cost['side']!=plan['side']:
        raise ValueError('cost_identity_invalid')
    if sha({k:v for k,v in cost.items() if k!='evidence_id'})!=cost['evidence_id']:
        raise ValueError('cost_digest_invalid')
    if not plan['close_time']<=cost['as_of_ms']<=plan['prepared_at_ms']:
        raise ValueError('join_clock_not_causal')
    for key in ('quote','depth','commission'):
        obj=market[key]
        if obj['symbol']!=plan['symbol'] or obj['source_ref']!=cost['source_refs'][key] or obj['observed_at_ms']>cost['as_of_ms']:
            raise ValueError('market_source_clock_invalid')
    if market['depth']['market_environment']!='binance_usdm_public':raise ValueError('not_public_book')
    for key in ('stop_price','target_price'):
        if D(str(joined['current_geometry'][key]))!=D(str(plan[key])):raise ValueError('geometry_conflict')
    if D(str(cost['estimated_cost_r']))!=D(str(plan['estimated_public_cost_r'])):
        raise ValueError('plan_cost_conflict')
    return dict(join_evidence_id=plan['join_evidence_id'],raw_market=market,
        joined=joined,job_completed_at_ms=r['completed_at_ms'],matched_duplicate_records=len(matches),
        features=book_features(market['depth'],plan['side']),
        attribution_contract='EXACT_ARCHIVED_JOIN_ID_COST_HASH_REFS_GEOMETRY_NOT_FULL_JOIN_DIGEST_REPLAY')


def main():
    p=argparse.ArgumentParser()
    for k in ('root','cohort','sources','output'):p.add_argument(k,type=Path)
    a=p.parse_args()
    if a.output.exists():raise ValueError('immutable_output_exists')
    cr=a.cohort.read_bytes();sr=a.sources.read_bytes();c=json.loads(cr);s=json.loads(sr)
    if hashlib.sha256(cr).hexdigest()!=s['cohort_sha256']:raise ValueError('cohort_hash_conflict')
    plans={r['candidate']:c['owners'][r['candidate']]['signal_plan'] for r in s['rows']}
    if not 1<=len(plans)<=512 or len(plans)!=len(s['rows']):raise ValueError('cohort_count_bound')
    wanted={(p['symbol'],p['close_time']) for p in plans.values()};events=defaultdict(list)
    def visit(event):
        if event['kind']!='MARKET_JOB_RESULT':return
        r=event['result'];key=(r.get('symbol'),r.get('close_time'))
        if key not in wanted:return
        if len(events[key])>=16:raise ValueError('event_variant_bound')
        events[key].append(event)
    day=datetime.fromtimestamp(min(t for sym,t in wanted)/1000,timezone.utc).date().isoformat()
    proof=scan(a.root/'data_lake/cpc_successor/entry_v2_coverage',day,visit,captured=s['proof']['captured_head'])
    rows=[];unknown=[]
    for original in s['rows']:
        cid=original['candidate'];plan=plans[cid]
        try:r=attach(plan,events[(plan['symbol'],plan['close_time'])])
        except (ValueError,KeyError,TypeError) as exc:
            unknown.append(dict(candidate=cid,reason=str(exc)));continue
        rows.append(dict(r,candidate=cid,symbol=plan['symbol'],side=plan['side'],
                         actual_outcome=original['outcome'],actual_net_usdt=original['net']))
    result=dict(rows=rows,unknown=unknown,denominator=len(plans),proof=proof,
        cohort_sha256=hashlib.sha256(cr).hexdigest(),sources_sha256=hashlib.sha256(sr).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        exchange_requests=0,financial_writes=0,threshold_search=False,economic_validation=False)
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps(dict(rows=len(rows),unknown=unknown,chain_verified=proof['terminal_head_verified'])))


if __name__=='__main__':main()
