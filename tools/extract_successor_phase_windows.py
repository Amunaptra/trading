"""Cold six-hour causal windows and post-close Public observations.

REST observed after evaluation is excluded from pre-entry causality. Public
post-close observations do not establish a hypothetical Demo exit/fill.
"""
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
import hashlib
import json
import math

ROOT = Path('/srv/ai-server/trading')
FIVE = 300_000


def price_identity(row):
    return tuple(float(row[k]) for k in ('open', 'high', 'low', 'close'))


def choose_visible(variants, cutoff):
    candidates = [v for v in variants if type(v.get('received_at_ms')) is int
                  and v['received_at_ms'] <= cutoff]
    if not candidates:
        return None, False
    prices = {price_identity(v) for v in candidates}
    return min(candidates, key=lambda v: v['received_at_ms']), len(prices) > 1


def main():
    source = ROOT/'research_lab/reports/successor_natural_loss_evidence_20261009T190445Z.json'
    raw = source.read_bytes()
    cohort = json.loads(raw)['rows']
    intervals = defaultdict(list)
    dates = set()
    for row in cohort:
        start = row['pattern']['decision_time'] - 6*3_600_000
        stop = int(datetime.fromisoformat(row['closed_at']).timestamp()*1000) + 2*3_600_000
        intervals[row['symbol']].append((start, stop))
        date = datetime.fromtimestamp(start/1000, timezone.utc).date()
        final = datetime.fromtimestamp(stop/1000, timezone.utc).date()
        while date <= final:
            dates.add(date.isoformat())
            date += timedelta(days=1)
    lake = ROOT/'data_lake/cpc_successor/entry_v2_coverage'
    files = sorted(p for date in dates for p in (lake/('date='+date)).glob('segment=*.jsonl'))
    if len(files) > 160:
        raise ValueError('cold_segment_bound')
    bars, scanned, parsed = defaultdict(lambda: defaultdict(list)), 0, 0
    for path in files:
        with path.open('rb') as handle:
            for line in handle:
                scanned += len(line)
                if scanned > 7*1024**3 or len(line) > 16*1024**2:
                    raise ValueError('cold_resource_bound')
                if not (b'"LIVE_CLOSED_RECEIPT"' in line or b'"REST_HISTORY_OBSERVATION"' in line):
                    continue
                event = json.loads(line)
                parsed += 1
                receipts = ([event['receipt']] if event.get('kind') == 'LIVE_CLOSED_RECEIPT'
                            else event.get('receipts', []))
                for receipt in receipts:
                    symbol, end = receipt.get('symbol'), receipt.get('close_time')
                    if symbol not in intervals or type(end) is not int or not any(
                            start <= end <= stop for start, stop in intervals[symbol]):
                        continue
                    if (receipt.get('market_environment') != 'binance_usdm_public'
                            or receipt.get('closed') is not True or receipt.get('timeframe') != '5m'
                            or not all(math.isfinite(v) and v > 0 for v in price_identity(receipt))):
                        raise ValueError('foreign_or_invalid_receipt')
                    variants = bars[symbol][end]
                    if not any(v['source_ref'] == receipt['source_ref'] for v in variants):
                        if len(variants) >= 16:
                            raise ValueError('receipt_variant_bound')
                        variants.append(receipt)
    result = []
    for row in cohort:
        p, symbol = row['pattern'], row['symbol']
        start, end, cutoff = p['decision_time']-6*3_600_000, p['signal_close_time'], p['as_of_ms']
        pre, conflicts = [], []
        post = []
        post_end = int(datetime.fromisoformat(row['closed_at']).timestamp()*1000)+2*3_600_000
        for at, variants in sorted(bars[symbol].items()):
            if start <= at <= end:
                chosen, conflict = choose_visible(variants, cutoff)
                if chosen:
                    pre.append(chosen)
                if conflict:
                    conflicts.append(at)
            elif end < at <= post_end:
                chosen, conflict = choose_visible(variants, 2**63-1)
                if conflict:
                    conflicts.append(at)
                if chosen:
                    post.append(chosen)
        result.append(dict(candidate=row['candidate'], symbol=symbol, side=row['side'],
            outcome=row['outcome'], net=row['net'], pattern=p, opened_at=row['opened_at'],
            closed_at=row['closed_at'], causal_pre_bars=pre, public_post_bars=post,
            conflicting_close_times=conflicts, requested_pre_start=start,
            requested_post_end=post_end, original_geometry=row['geometry']))
    path = ROOT/'research_lab/reports'/('successor_phase_windows_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    proof = dict(rows=result, source=str(source), source_sha256=hashlib.sha256(raw).hexdigest(),
        files=len(files), bytes_scanned=scanned, receipt_events_parsed=parsed,
        exchange_requests=0, financial_writes=0, authority='COLD_RESEARCH_ONLY',
        role='PUBLIC_CAUSAL_PRICE_WINDOWS_NOT_CONTINUOUS_DEMO_EXECUTION_PATH')
    path.write_text(json.dumps(proof, indent=2, allow_nan=False), encoding='utf-8')
    print(json.dumps(dict(report=str(path), count=len(result), bytes_scanned=scanned,
        receipt_events_parsed=parsed, conflicts=sum(bool(r['conflicting_close_times']) for r in result),
        min_pre_bars=min(len(r['causal_pre_bars']) for r in result))))


if __name__ == '__main__':
    main()
