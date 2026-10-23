"""One-shot frozen-pilot evidence review. No network, policy edits or orders."""
import argparse
import base64
from collections import Counter
from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
import math
from pathlib import Path

from .barrier_inventory_v2 import compare_room
from .run_structure_sweep import _atomic_json

def digest(data):return hashlib.sha256(data).hexdigest()

def geometric_path(item, receipts):
    """Fixed 12-bar PUBLIC price-path diagnostic, never a fill/PnL simulation."""
    sign=1 if item['side']=='long' else -1
    entry=item['original_entry'];stop=item['original_stop'];target=item['original_target'];risk=sign*(entry-stop)
    mfe=mae=0.;level=(item['comparison']['ALL_CONFIRMED_LEGACY']['nearest_barrier'] or {}).get('price')
    level_touch=None
    for i in range(1,13):
        end=item['close_time']+i*300000;r=receipts.get((item['symbol'],end))
        if r is None:return dict(state='CENSORED_OR_SOURCE_GAP',observed_bars=i-1,mfe_r=mfe,mae_r=mae,legacy_level_first_touch_bar=level_touch)
        high=float(r['high']);low=float(r['low'])
        mfe=max(mfe,((high-entry) if sign>0 else (entry-low))/risk)
        mae=max(mae,((entry-low) if sign>0 else (high-entry))/risk)
        sl=low<=stop if sign>0 else high>=stop;tp=high>=target if sign>0 else low<=target
        if level is not None and level_touch is None and low<=level<=high:level_touch=i
        if sl or tp:
            # First future candle starts before actual receipt/join; its ordering
            # relative to admissible entry is unknown. Never call it a fill win.
            state=('FIRST_FUTURE_BAR_TOUCH_AMBIGUOUS' if i==1 else 'SAME_BAR_STOP_TARGET_AMBIGUOUS' if sl and tp else 'TARGET_TOUCH_FIRST' if tp else 'STOP_TOUCH_FIRST')
            return dict(state=state,observed_bars=i,mfe_r=mfe,mae_r=mae,legacy_level_first_touch_bar=level_touch)
    return dict(state='NO_STOP_OR_TARGET_TOUCH_60M',observed_bars=12,mfe_r=mfe,mae_r=mae,legacy_level_first_touch_bar=level_touch)

def decode_context(row):
    packed=base64.b64decode(row['barriers_gzip_base64'],validate=True)
    with gzip.GzipFile(fileobj=io.BytesIO(packed)) as stream:raw=stream.read(2000001)
    if len(raw)>2000000 or digest(raw)!=row['barriers_sha256']:raise ValueError('context_archive_hash_or_bound')
    barriers=json.loads(raw)
    if set(barriers)!={'long','short'} or any(len(barriers[s])>720 for s in barriers):raise ValueError('inventory_bound')
    return barriers

def analyze(rows):
    starts=[i for i,r in enumerate(rows) if r['kind']=='PILOT_STARTED']
    if not starts:raise ValueError('no_enabled_generation_in_bounded_capture')
    rows=rows[starts[-1]:];start=rows[0];policy=start['entry_policy']
    if start['policy'].get('market_reads_enabled') is not True:raise ValueError('latest_generation_market_owner_disabled')
    if any(start.get(k)!='NONE' for k in ('runtime_authority','execution_authority')) or start.get('eligible_for_execution') is not False:raise ValueError('authority_invalid')
    contexts={};funnel=Counter();observations=[];markets=[];receipts={}
    for row in rows:
        if (row.get('policy_sha256',start['policy_sha256'])!=start['policy_sha256']
            or row.get('entry_policy_sha256',start['entry_policy_sha256'])!=start['entry_policy_sha256']):
            raise ValueError('mixed_generation_policy_hashes')
        if row['kind']=='CONTEXT_FROZEN':
            contexts[(row['symbol'],row['decision_time'])]=decode_context(row)
        elif row['kind']=='LIVE_CLOSED_RECEIPT':
            receipt=row['receipt'];key=(receipt['symbol'],receipt['close_time'])
            if key in receipts:raise ValueError('duplicate_live_receipt')
            receipts[key]=receipt
        elif row['kind']=='PATTERN_EVALUATION':
            for side,result in row['results'].items():
                reason='|'.join(result.get('reason_codes',[]));funnel[result['status']+':'+reason]+=1
                if not result.get('pattern_observed'):continue
                inventory=contexts[(row['symbol'],result['decision_time'])][side]
                if row['recorded_at_ms']<result['as_of_ms']:raise ValueError('evaluation_audit_clock_invalid')
                comparison=compare_room(inventory,side=side,reference=result['signal_reference'],risk_distance=result['risk_distance'],
                    context_time=result['decision_time'],as_of_ms=result['as_of_ms'],minimum_room_r=policy['min_remaining_target_space_r'])
                baseline=comparison['ALL_CONFIRMED_LEGACY'];hypothesis=comparison['UNBROKEN_ONLY_HYPOTHESIS']
                if (baseline['nearest_barrier'] or {}).get('barrier_id')!=(result.get('barrier_evidence') or {}).get('barrier_id'):raise ValueError('baseline_barrier_not_reproduced')
                room=baseline['remaining_target_space_r'];expected=result['remaining_target_space_r']
                if (room is None)!=(expected is None) or (room is not None and not math.isclose(room,expected,rel_tol=1e-12)):raise ValueError('baseline_room_not_reproduced')
                if not math.isclose(result['target_price'],result['signal_reference']+(1 if side=='long' else -1)*policy['gross_target_r']*result['risk_distance'],rel_tol=1e-12):raise ValueError('frozen_target_mismatch')
                observations.append(dict(symbol=row['symbol'],side=side,context_time=result['decision_time'],close_time=row['close_time'],
                    route=result['route'],original_status=result['status'],original_reasons=result['reason_codes'],
                    original_entry=result['signal_reference'],original_stop=result['stop_price'],original_target=result['target_price'],
                    source_evidence_id=result['source_evidence_id'],comparison=comparison,
                    hypothetical_structural_pass=hypothesis['geometry_state']=='ROOM_BOUND_PASSED' and result['entry_extension_r']<=policy['max_entry_extension_r']))
        elif row['kind']=='MARKET_JOB_RESULT':
            result=row['result'];markets.append({k:result.get(k) for k in ('symbol','close_time','job_id','status','reason_codes','close_to_join_ms','joins')})
    for item in observations:item['public_price_path_diagnostic_60m']=geometric_path(item,receipts)
    first={}
    for item in observations:first.setdefault((item['symbol'],item['context_time'],item['side']),item)
    def summarize(items):
        items=list(items);baseline=sum(x['original_status']=='ENTRY_WINDOW_OBSERVED' for x in items)
        hypothetical=sum(x['hypothetical_structural_pass'] for x in items)
        added=[x for x in items if x['original_status']!='ENTRY_WINDOW_OBSERVED' and x['hypothetical_structural_pass']]
        return dict(pattern_observations=len(items),baseline_structural_passes=baseline,hypothetical_structural_passes=hypothetical,
            additional_structural_passes=len(added),nearest_level_lifecycle=dict(Counter((x['comparison']['ALL_CONFIRMED_LEGACY']['nearest_barrier'] or {}).get('lifecycle_state','UNKNOWN') for x in items)),
            added_symbols=dict(Counter(x['symbol'] for x in added)),
            baseline_public_path_states=dict(Counter(x['public_price_path_diagnostic_60m']['state'] for x in items if x['original_status']=='ENTRY_WINDOW_OBSERVED')),
            additional_hypothesis_public_path_states=dict(Counter(x['public_price_path_diagnostic_60m']['state'] for x in added)),
            warning='First-pattern-per-symbol-context-side reduces repeats, NOT independent trades or economic outcomes.')
    return dict(schema_version='CPCSuccessorPilotBarrierReviewV2',runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
        economic_validation=False,additional_exchange_requests=0,exchange_writes=0,original_geometry_changed=False,live_policy_changed=False,
        generation_started_at_ms=start['recorded_at_ms'],generation_policy_sha256=start['policy_sha256'],entry_policy_sha256=start['entry_policy_sha256'],
        actual_closed_receipts=len(receipts),side_funnel=dict(funnel),observation_summary=summarize(observations),first_pattern_setup_summary=summarize(first.values()),
        market_result_count=len(markets),market_join_statuses=dict(Counter(j['status'] for m in markets for j in (m.get('joins') or {}).values())),
        market_unavailable_reasons=dict(Counter('|'.join(m['reason_codes']) for m in markets if m['status']=='UNAVAILABLE')),
        observations=observations,market_results=markets,
        limitations=['UNBROKEN_ONLY_IS_HYPOTHESIS_NOT_PROMOTED','CROSSED_RETURNED_LEVELS_CAN_REMAIN_RELEVANT',
            'NO_HISTORICAL_FEES_OR_FILLS_INVENTED_FOR_REJECTED_WINDOWS','REPEATS_NOT_INDEPENDENT_TRADES',
            'PUBLIC_60M_PATH_IS_NOT_FILL_PNL_EXPECTANCY_OR_HARD_BARRIER_VALIDATION',
            'FIRST_FUTURE_BAR_TOUCH_TIMING_UNOBSERVABLE','MFE_MAE_PUBLIC_BAR_EXTREMES_NOT_EXECUTABLE',
            '12_SYMBOL_COVERAGE_ONLY'])

def run(root):
    root=Path(root).resolve();paths=sorted((root/'data_lake/cpc_successor/entry_v2_pilot').glob('date=*/events.jsonl'))
    if not 1<=len(paths)<=2:raise ValueError('bounded_review_requires_one_or_two_partitions')
    if sum(p.stat().st_size for p in paths)>16777216:raise ValueError('bounded_review_input_above_16MiB')
    rows=[];sources=[];previous=None
    for path in paths:
        # Capture a complete fixed prefix. Concurrent append cannot change evidence.
        with path.open('rb') as stream:raw=stream.read(16777217)
        if len(raw)>16777216:raise ValueError('input_capture_resource_bound')
        cut=raw.rfind(b'\n')+1;raw=raw[:cut]
        sources.append(dict(path=str(path.relative_to(root)),captured_bytes=len(raw),sha256=digest(raw)))
        for line in raw.splitlines():
            if len(line)>1000000 or len(rows)>=8192:raise ValueError('audit_row_or_count_bound')
            row=json.loads(line);claim=row.pop('record_sha256')
            if row['previous_record_sha256']!=previous:raise ValueError('audit_chain_predecessor_mismatch')
            if claim!=digest(json.dumps(row,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()):raise ValueError('audit_chain_hash_mismatch')
            previous=claim;rows.append(row)
    if sum(s['captured_bytes'] for s in sources)>16777216:raise ValueError('combined_capture_resource_bound')
    result=analyze(rows);result.update(verified_at_utc=datetime.now(timezone.utc).isoformat(),captured_sources=sources,
        total_hash_verified_rows=len(rows),last_verified_audit_hash=previous,
        analysis_source_hashes={name:digest((root/'research_lab/cpc_successor_v1'/name).read_bytes())
            for name in ('run_pilot_barrier_review_v2.py','barrier_inventory_v2.py','entry_window_v2.py')})
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    root=a.root.resolve();output=a.output.resolve()
    if output.parent!=(root/'research_lab/reports').resolve() or not output.name.startswith('cpc_successor_pilot_barrier_review_v2_') or output.exists():raise ValueError('new_dated_report_required')
    report=run(root);_atomic_json(output,report)
    print(json.dumps({k:v for k,v in report.items() if k not in ('observations','market_results','side_funnel')},indent=2))

if __name__=='__main__':main()
