"""One-shot fixed-cohort read-only review. No HTTP, config or ledger writes."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

from research_lab.alpha_program_v1.shared_public_store import SharedPublicStore
from research_lab.alpha_program_v1.cpc_feature_snapshot import _bars
from .barrier_inventory_v2 import HOUR
from .barrier_relevance_v2 import classify_roles,compare_relevance,CONTRACT_ID
from .run_pilot_barrier_review_v2 import analyze,decode_context

def digest(raw):return hashlib.sha256(raw).hexdigest()

def frozen_rows(root, source_report):
    sources=source_report['captured_sources']
    if not 1<=len(sources)<=2 or sum(s['captured_bytes'] for s in sources)>16777216:
        raise ValueError('fixed_input_resource_bound')
    rows=[];previous=None
    for source in sources:
        name=source['path']
        if not re.fullmatch(r'data_lake/cpc_successor/entry_v2_pilot/date=\d{4}-\d{2}-\d{2}/events.jsonl',name):
            raise ValueError('fixed_source_scope_invalid')
        count=source['captured_bytes']
        if type(count) is not int or not 0<=count<=16777216:raise ValueError('fixed_prefix_bound')
        with (root/name).open('rb') as stream:raw=stream.read(count)
        if len(raw)!=count or digest(raw)!=source['sha256']:raise ValueError('fixed_prefix_changed')
        for line in raw.splitlines():
            if len(line)>1000000 or len(rows)>=8192:raise ValueError('fixed_row_resource_bound')
            row=json.loads(line);claim=row.pop('record_sha256')
            if row['previous_record_sha256']!=previous or claim!=digest(json.dumps(row,sort_keys=True,
                separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()):raise ValueError('fixed_chain_invalid')
            previous=claim;rows.append(row)
    if previous!=source_report['last_verified_audit_hash']:raise ValueError('fixed_chain_head_changed')
    return rows

def summarize(items):
    items=list(items);valid=[x for x in items if x['relevance_status']=='RECONSTRUCTED_EXACTLY']
    added=[x for x in valid if x['hypothetical_structural_pass'] and x['original_status']!='ENTRY_WINDOW_OBSERVED']
    lost=[x for x in valid if not x['hypothetical_structural_pass'] and x['original_status']=='ENTRY_WINDOW_OBSERVED']
    return dict(pattern_observations=len(items),exact_reconstructions=len(valid),unavailable=len(items)-len(valid),
        baseline_structural_passes=sum(x['original_status']=='ENTRY_WINDOW_OBSERVED' for x in items),
        hypothetical_structural_passes=sum(x['hypothetical_structural_pass'] for x in valid),
        additional_structural_passes=len(added),baseline_passes_lost_to_unknown_next_level=len(lost),
        added_by_side=dict(Counter(x['side'] for x in added)),added_symbols=dict(Counter(x['symbol'] for x in added)),
        additional_public_path_states=dict(Counter(x['public_price_path_diagnostic_60m']['state'] for x in added)),
        baseline_nearest_roles=dict(Counter(x['baseline_nearest_role'] for x in valid)),
        warning='Public geometric paths, not executed trades, fees, expectancy or independent observations.')

def review(rows, source_report, bar_reader):
    reproduced=analyze(rows)
    if reproduced['observations']!=source_report['observations']:raise ValueError('frozen_report_observation_mismatch')
    start=next(r for r in reversed(rows) if r['kind']=='PILOT_STARTED')
    generation=rows[rows.index(start):];policy=start['entry_policy']
    contexts={}
    for row in generation:
        if row['kind']!='CONTEXT_FROZEN':continue
        key=(row['symbol'],row['decision_time'])
        if key in contexts:raise ValueError('duplicate_frozen_context')
        contexts[key]=row
    if len(contexts)>168:raise ValueError('context_query_resource_bound')
    role_cache={};sources=[];observations=[]
    for original in reproduced['observations']:
        symbol=original['symbol'];side=original['side'];decision=original['context_time'];key=(symbol,decision)
        if key not in role_cache:
            context=contexts[key];archive=decode_context(context)
            if context['receipt_cutoff_ms']>original['comparison']['as_of_ms']:
                raise ValueError('future_context_receipt_cutoff')
            try:
                bars=bar_reader(symbol,decision,context['receipt_cutoff_ms'])
                classified={s:classify_roles(bars,archive[s],side=s,context_time=decision) for s in ('long','short')}
                role_cache[key]=(classified,None)
                sources.append(dict(symbol=symbol,context_time=decision,receipt_cutoff_ms=context['receipt_cutoff_ms'],
                    bar_count=len(bars),bars_sha256=digest(json.dumps(bars,sort_keys=True,allow_nan=False).encode()),
                    frozen_archive_sha256=context['barriers_sha256']))
            except (ValueError,KeyError,TypeError) as exc:
                role_cache[key]=(None,type(exc).__name__+':'+str(exc))
        roles,error=role_cache[key];item=dict(original)
        if error:
            item.update(relevance_status='UNAVAILABLE',hypothetical_structural_pass=False,relevance_error=error)
        else:
            comparison=compare_relevance(roles[side],side=side,reference=original['original_entry'],
                risk_distance=original['comparison']['risk_distance'],context_time=decision,
                as_of_ms=original['comparison']['as_of_ms'],minimum_room_r=policy['min_remaining_target_space_r'])
            baseline=comparison['ALL_CONFIRMED_LEGACY'];old=original['comparison']['ALL_CONFIRMED_LEGACY']
            if baseline!=old:raise ValueError('relevance_baseline_changed')
            nearest=old['nearest_barrier'];role=next((r['role_hypothesis'] for r in roles[side]
                if nearest is not None and r['barrier_id']==nearest['barrier_id']),'UNKNOWN')
            extension=(1 if side=='long' else -1)*(original['original_entry']-next(r for r in generation
                if r['kind']=='PATTERN_EVALUATION' and r['symbol']==symbol and r['close_time']==original['close_time'])
                ['results'][side]['frozen_breakout_level'])/original['comparison']['risk_distance']
            item.update(relevance_status='RECONSTRUCTED_EXACTLY',relevance_comparison=comparison,
                baseline_nearest_role=role,hypothetical_structural_pass=(comparison['RETURN_REJECTION_HYPOTHESIS']
                ['geometry_state']=='ROOM_BOUND_PASSED' and extension<=policy['max_entry_extension_r']))
        observations.append(item)
    first={}
    for item in observations:first.setdefault((item['symbol'],item['context_time'],item['side']),item)
    return dict(schema_version='CPCSuccessorBarrierRelevanceReviewV2',contract_id=CONTRACT_ID,
        runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,economic_validation=False,
        original_geometry_changed=False,live_policy_changed=False,additional_exchange_requests=0,exchange_writes=0,
        original_generation_started_at_ms=reproduced['generation_started_at_ms'],
        entry_policy_sha256=reproduced['entry_policy_sha256'],observation_summary=summarize(observations),
        first_pattern_summary=summarize(first.values()),context_reconstruction_sources=sources,observations=observations,
        limitations=['HYPOTHESIS_NOT_PROMOTED','FIXED_ORIGINAL_COHORT_NO_WINNER_SELECTION',
            'MISSING_CONTEXT_NOT_REPLACED_WITH_NEWER_RECEIPTS','RETURN_WITHOUT_RETEST_NOT_PROVEN_IRRELEVANT',
            'FIRST_FUTURE_BAR_AND_SAME_BAR_TIMING_AMBIGUOUS','NO_DEMO_FILLS_FEES_OR_ECONOMIC_VALIDATION'])

def run(root, source_path):
    root=Path(root).resolve();source_path=Path(source_path).resolve()
    if source_path.parent!=(root/'research_lab/reports').resolve():raise ValueError('source_report_scope_invalid')
    raw=source_path.read_bytes()
    if len(raw)>4194304:raise ValueError('source_report_resource_bound')
    source=json.loads(raw);rows=frozen_rows(root,source)
    with SharedPublicStore(root,readonly=True) as store:
        def reader(symbol,decision,cutoff):
            raw=list(store.db.execute("SELECT payload FROM observations WHERE kind='klines' AND symbol=? "
                "AND event>=? AND event<=? AND json_extract(payload,'$.received_at_ms')<=? ORDER BY event,ref LIMIT 3201",
                (symbol,decision-1599*HOUR,decision,cutoff)))
            if len(raw)>3200 or sum(len(r[0]) for r in raw)>4194304:raise ValueError('context_observation_resource_bound')
            bars,conflicts=_bars([json.loads(r[0]) for r in raw],symbol,decision,cutoff)
            if conflicts or len(bars)!=1600:raise ValueError('original_context_missing_or_conflicting')
            return bars
        report=review(rows,source,reader)
    report.update(verified_at_utc=datetime.now(timezone.utc).isoformat(),source_report_sha256=digest(raw),
        fixed_captured_sources=source['captured_sources'],fixed_audit_head=source['last_verified_audit_hash'],
        analysis_source_hashes={n:digest((root/'research_lab/cpc_successor_v1'/n).read_bytes()) for n in (
            'barrier_relevance_v2.py','run_barrier_relevance_review_v2.py','barrier_inventory_v2.py','run_pilot_barrier_review_v2.py')})
    return report
