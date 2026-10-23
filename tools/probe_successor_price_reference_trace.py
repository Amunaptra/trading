"""Actual frozen trace -> existing price owner + reference adapter; no orders."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import tempfile
from tools.analyze_successor_delayed_native_trace import decode
from research_lab.cpc_successor_v1.price_owner_reference_store_v3 import PriceReferenceStore

def probe(source,policy=None):
    if source['missing'] or source['matched']!=34:raise ValueError('whole_frozen_trace')
    outputs=[];last={};repairs=0
    with tempfile.TemporaryDirectory() as folder:
        store=PriceReferenceStore(Path(folder)/'price.sqlite3')
        for item in sorted(source['rows'],key=lambda r:(r['event']['close_time'],r['event']['symbol'])):
            native,_=decode(item);event=item['event'];symbol=event['symbol'];at=event['recorded_at_ms']
            import gzip
            body=json.loads(gzip.decompress(base64.b64decode(event['aggressor_flow_evidence']['gzip_base64'],validate=True)))
            receipts=sorted(body['work']['receipts'],key=lambda r:r['close_time'])
            previous=store.load(symbol,as_of_ms=at) if symbol in last else None
            refs=[r for r in event['results'].values() if isinstance(r,dict) and 'frozen_breakout_level' in r]
            context=store.apply_batch([dict(symbol=symbol,context_close=native['decision_time'],
                as_of_ms=at,references=refs)])[0]
            if context['new_events'] or previous is not None and previous.price!=context['owner'].price:
                raise ValueError('context_reseeded_price')
            needed=[r for r in receipts if symbol not in last or r['close_time']>last[symbol]]
            if symbol in last and (not needed or needed[0]['close_time']!=last[symbol]+300000):raise ValueError('sampled_trace_gap_not_recoverable')
            first=symbol not in last
            requests=[dict(symbol=symbol,bar=r,as_of_ms=at,
                emit_new_events=not first and r['close_time']==event['close_time']) for r in needed]
            if not first:repairs+=max(0,len(requests)-1)
            transitions=store.apply_batch(requests)
            last[symbol]=event['close_time'];state=transitions[-1]['owner']
            resumed=PriceReferenceStore(store.path).load(symbol,as_of_ms=at)
            if resumed!=state:raise ValueError('restart_state_difference')
            coverage=store.coverage(native,as_of_ms=at) if native.get('pattern_observed') else None
            outputs.append(dict(symbol=symbol,close_time=event['close_time'],context_close=state.context_close,
                native_status=native['status'],context_only_births=0,price_revision=state.price_revision,
                genuine_current_price_events=transitions[-1]['new_events'] if not first else (),
                stored_reference_coverage=coverage,restarted_owner_equal=True,
                earlier_price_history_unknown=True))
            if policy is not None:
                from research_lab.cpc_successor_v1.price_owned_entry_planner_v3 import plan
                pivot=native.get('barrier_evidence')
                outputs[-1]['price_owned_proposal']=plan(store,symbol=symbol,side='long',as_of_ms=at,
                    policy=policy,confirmed_barriers=[pivot] if pivot else [])
                outputs[-1]['full_original_context_pivot_inventory_available']=False
        return dict(rows=outputs,decisions=len(outputs),symbols=len(last),
            sampled_trace_gap_bars_recovered=repairs,actual_feed_outage_inferred=False,
            earlier_sampled_bars_published_as_new_births=False,all_context_refresh_price_states_equal=True,
            all_restart_states_equal=True,temporary_sqlite_only=True,
            economic_validation=False,price_owned_entry_policy_installed=False,
            exchange_requests=0,financial_writes=0,runtime_authority='NONE')

def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--policy',type=Path);args=p.parse_args()
    if args.output.exists():raise ValueError('immutable_output')
    raw=args.source.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='8cd177ccc4c9107b73a432a53fd8b3004d0d5655389fe1b8cec991e9b385e6bc':raise ValueError('trace_pin')
    policy=json.loads(args.policy.read_bytes()) if args.policy else None
    result=probe(json.loads(raw),policy);result['source_sha256']=hashlib.sha256(raw).hexdigest()
    if args.policy:result['research_policy_sha256']=hashlib.sha256(args.policy.read_bytes()).hexdigest()
    result['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with args.output.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))

if __name__=='__main__':main()
