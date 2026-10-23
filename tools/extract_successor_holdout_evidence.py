"""Cold exact-source pattern join for a frozen holdout; receipts stay causal."""
from collections import defaultdict
from datetime import datetime,timezone
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT=Path('/srv/ai-server/trading')


def choose_pattern(events, signal):
    matches=[p for p in events if p.get('source_evidence_id')==signal['source_evidence_id']
        and p.get('signal_close_time')==signal['close_time']
        and p.get('as_of_ms',2**63)<signal['prepared_at_ms']+1]
    return min(matches,key=lambda p:p['as_of_ms']) if matches else None


def main():
    source=Path(sys.argv[1]);raw=source.read_bytes();cohort=json.loads(raw)['rows']
    if not cohort or len(cohort)>100: raise ValueError('holdout_bound_or_empty')
    symbols={r['symbol'] for r in cohort}
    starts=[r['signal_plan']['close_time']-7*3_600_000 for r in cohort]
    end=max(r['signal_plan']['close_time'] for r in cohort)
    start=min(starts)
    dates={datetime.fromtimestamp(at/1000,timezone.utc).date().isoformat() for at in (start,end)}
    if end-start>24*3_600_000:raise ValueError('holdout_time_bound')
    files=sorted(p for date in dates for p in (ROOT/'data_lake/cpc_successor/entry_v2_coverage'/('date='+date)).glob('segment=*.jsonl'))
    if len(files)>64:raise ValueError('cold_segment_bound')
    patterns=defaultdict(list);bars=defaultdict(lambda:defaultdict(list));scanned=0
    for path in files:
        with path.open('rb') as handle:
            for line in handle:
                scanned+=len(line)
                if scanned>3*1024**3 or len(line)>16*1024**2:raise ValueError('cold_resource_bound')
                if not any(k in line for k in (b'"PATTERN_EVALUATION"',b'"LIVE_CLOSED_RECEIPT"',b'"REST_HISTORY_OBSERVATION"')):continue
                event=json.loads(line);kind=event.get('kind')
                if kind=='PATTERN_EVALUATION':
                    if event.get('symbol') in symbols and start<=event.get('close_time',0)<=end:
                        for side,p in (event.get('results') or {}).items():
                            if p.get('signal_close_time'):
                                patterns[(event['symbol'],side,p['signal_close_time'])].append(p)
                    continue
                receipts=[event['receipt']] if kind=='LIVE_CLOSED_RECEIPT' else event.get('receipts',[])
                for r in receipts:
                    if r.get('symbol') not in symbols or not start<=r.get('close_time',0)<=end:continue
                    if r.get('market_environment')!='binance_usdm_public' or r.get('timeframe')!='5m' or r.get('closed') is not True:
                        raise ValueError('receipt_environment_invalid')
                    if not all(math.isfinite(float(r[k])) and float(r[k])>0 for k in ('open','high','low','close')):
                        raise ValueError('receipt_price_invalid')
                    variants=bars[r['symbol']][r['close_time']]
                    if not any(v['source_ref']==r['source_ref'] for v in variants):
                        if len(variants)>=16:raise ValueError('receipt_variant_bound')
                        variants.append(r)
    rows=[];unknown=[]
    for r in cohort:
        signal=r['signal_plan'];p=choose_pattern(patterns[(r['symbol'],r['side'],signal['close_time'])],signal)
        if p is None:
            unknown.append(dict(candidate=r['successor_candidate_id'],reason='exact_causal_pattern_missing'));continue
        pre=[];conflicts=[]
        for at,variants in sorted(bars[r['symbol']].items()):
            if not p['decision_time']-6*3_600_000<=at<=p['signal_close_time']:continue
            visible=[v for v in variants if v['received_at_ms']<=p['as_of_ms']]
            if visible:
                if len({tuple(float(v[k]) for k in ('open','high','low','close')) for v in visible})>1:conflicts.append(at)
                pre.append(min(visible,key=lambda v:v['received_at_ms']))
        rows.append(dict(candidate=r['successor_candidate_id'],symbol=r['symbol'],side=r['side'],outcome=r['outcome'],
            net=r['net_pnl_usdt'],pattern=p,causal_pre_bars=pre,conflicting_close_times=conflicts,
            opened_at=r['opened_at'],closed_at=r['closed_at']))
    proof=dict(rows=rows,unavailable=unknown,source_sha256=hashlib.sha256(raw).hexdigest(),bytes_scanned=scanned,
        cutoff_contract='EXACT_IMMUTABLE_SOURCE_ID_PATTERN_AND_RECEIPTS_NO_LATER_THAN_ORIGINAL_EVALUATION',
        exchange_requests=0,financial_writes=0,runtime_authority='NONE')
    artifact=ROOT/'research_lab/reports'/('successor_holdout_evidence_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    if artifact.exists():raise ValueError('new_artifact_required')
    artifact.write_text(json.dumps(proof,indent=2,allow_nan=False),encoding='utf-8')
    print(json.dumps(dict(report=str(artifact),count=len(rows),unavailable=unknown,bytes_scanned=scanned)))


if __name__=='__main__':main()
