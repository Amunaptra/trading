"""Sealed context diagnostic; never an order, portfolio, or strategy backtest."""
import csv
from collections import defaultdict, Counter
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import statistics
import zipfile

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/liquidation_causal_contrast_20261016')
PROTOCOL_SHA = 'ff42d9a3b99825b5303927a17b84420bb668e70326dd2e8cfbd3408739e74524'
FACTS_IMPL = 'e9cadc28239e183b64b5e2c313989a496fa280861854a2d0b08a3a8a2a5f0337'
D = Decimal


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def price_return(entry, exit_price, bp):
    """Long, normalized by entry notional; friction on both cash notionals."""
    ratio = D(str(exit_price)) / D(str(entry))
    gross = ratio - 1
    return gross, gross - D(bp) / 10000 * (1 + ratio)


def observed_funding(records, start, end, reference):
    """Observed cash only: absence is NOT proof of no missing settlement."""
    selected = [r for t, r in sorted(records.items()) if start < t <= end]
    if any(r is None for r in selected):
        return None
    return sum((-r[0] * r[1] / reference for r in selected), D(0))


def stats(rows, field):
    values = [r[field] for r in rows if r.get(field) is not None]
    return dict(n=len(values), mean=statistics.mean(values) if values else None,
                median=statistics.median(values) if values else None,
                positive=sum(v > 0 for v in values))


def main():
    facts_path = STAGE / 'liquidation_causal_contrast_facts_20261016_v1.json'
    prices_path = STAGE / 'liquidation_causal_contrast_prices_20261016_v1.json'
    facts = json.loads(facts_path.read_bytes())
    manifest = json.loads(prices_path.read_bytes())
    if (facts['protocol_sha256'] != PROTOCOL_SHA or manifest['protocol_sha256'] != PROTOCOL_SHA
            or facts['implementation_sha256'] != FACTS_IMPL
            or facts['independent_price_or_outcome_read'] is not False
            or manifest['state'] not in ('COMPLETE', 'COMPLETE_WITH_UNAVAILABLE')):
        raise ValueError('sealed_input_identity')
    prices = {}; hashes = {}
    for item in manifest['files'].values():
        if item['status'] != 'VERIFIED':
            continue
        path = Path(item['path'])
        if sha(path) != item['sha256']:
            raise ValueError('archive_drift')
        hashes[str(path)] = item['sha256']
        with zipfile.ZipFile(path) as archive:
            with archive.open(archive.namelist()[0]) as stream:
                for row in csv.DictReader(io.TextIOWrapper(stream)):
                    key = (item['symbol'], int(row['open_time']))
                    value = D(row['open'])
                    if value <= 0 or not value.is_finite() or key in prices:
                        raise ValueError('unique_positive_open')
                    prices[key] = value
    # Closed receipt partitions only. Verify chain from genesis, not merely
    # JSON syntax. Raw payload retains Mark; the cache does not.
    funding = defaultdict(dict); funding_files = {}; funding_counts = {}
    base = ROOT / 'data_lake/market_state/binance_usdm/funding_settlements'
    for symbol in ('BTCUSDT', 'ETHUSDT'):
        previous = ''; sequence = 0; n = 0
        paths = sorted(base.glob(f'date=*/symbol={symbol}/observations.jsonl'))
        for path in paths:
            if path.parent.parent.name >= 'date=2026-10-16':
                continue
            data = path.read_bytes(); funding_files[str(path)] = hashlib.sha256(data).hexdigest()
            for line in data.splitlines():
                envelope = json.loads(line); record = envelope['record']
                body = {k: envelope[k] for k in ('record', 'previous_hash', 'sequence')}
                digest = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()
                if (digest != envelope['record_hash'] or envelope['previous_hash'] != previous
                        or envelope['sequence'] != sequence + 1):
                    raise ValueError('funding_chain')
                previous = digest; sequence += 1; n += 1
                if (record['symbol'] != symbol or record['market_environment'] != 'binance_usdm_public'
                        or record['timestamp'] > record['requested_at_ms']
                        or record['requested_at_ms'] > record['received_at_ms']):
                    raise ValueError('funding_identity_clock')
                raw = record['raw_payload']
                if raw.get('rateType', 'Regular') != 'Regular':
                    continue
                stamp = int(record['timestamp'])
                if int(raw['fundingTime']) != stamp or raw['symbol'] != symbol:
                    raise ValueError('funding_raw_identity')
                rate = D(record['funding_rate']); mark = D(raw.get('markPrice', 'NaN'))
                value = (rate, mark) if rate.is_finite() and mark.is_finite() and mark > 0 else None
                if value is not None and rate != D(raw['fundingRate']):
                    raise ValueError('funding_rate_parity')
                if stamp in funding[symbol] and funding[symbol][stamp] != value:
                    funding[symbol][stamp] = None
                else:
                    funding[symbol][stamp] = value
        funding_counts[symbol] = dict(chain_rows=n, distinct_timestamps=len(funding[symbol]),
                                     conflicts_or_missing_mark=sum(v is None for v in funding[symbol].values()))
    rows = []
    for fact in facts['rows']:
        if fact['status'] != 'OBSERVED_TAIL':
            continue
        for hours in (1, 4):
            start = fact['reference_ms']; end = start + hours * 3600000
            row = dict(symbol=fact['symbol'], bin_start_ms=fact['bin_start_ms'], reference_ms=start,
                       outcome_ms=end, horizon_hours=hours, group=fact['oi_group']+'/'+fact['flow_state'],
                       utc_day=datetime.fromtimestamp(fact['bin_start_ms']/1000, timezone.utc).strftime('%Y-%m-%d'))
            if start >= facts['assessment_end_ms'] or end >= facts['assessment_end_ms']:
                row['status'] = 'CENSORED'
            elif (fact['symbol'], start) not in prices or (fact['symbol'], end) not in prices:
                row['status'] = 'UNKNOWN_PRICE'
            else:
                entry = prices[(fact['symbol'], start)]; exit_price = prices[(fact['symbol'], end)]
                gross, _ = price_return(entry, exit_price, 0)
                observed = observed_funding(funding[fact['symbol']], start, end, entry)
                row.update(status='PRICE_OBSERVED', reference_open=str(entry), outcome_open=str(exit_price),
                           gross_bp=float(gross*10000), observed_funding_bp=None if observed is None else float(observed*10000),
                           funding_coverage='UNVERIFIED_NO_SCHEDULE_OR_CAPTURE_COMPLETENESS_CONTRACT',
                           fully_net_bp=None)
                for bp in (5, 10, 20):
                    _, after = price_return(entry, exit_price, bp)
                    row[f'price_minus_friction_{bp}bp'] = float(after*10000)
                    row[f'observed_cash_adjusted_{bp}bp_NOT_FULLY_NET'] = None if observed is None else float((after+observed)*10000)
            rows.append(row)
    fields = ['gross_bp', 'price_minus_friction_5bp', 'price_minus_friction_10bp',
              'price_minus_friction_20bp', 'observed_funding_bp', 'fully_net_bp']
    groups = {}; daily = {}
    for hours in (1, 4):
        for group in sorted({r['group'] for r in rows}):
            subset = [r for r in rows if r['horizon_hours'] == hours and r['group'] == group]
            groups[f'{hours}h/{group}'] = dict(status_counts=dict(Counter(r['status'] for r in subset)),
                                             fields={f: stats(subset, f) for f in fields})
            for day in sorted({r['utc_day'] for r in subset}):
                selected = [r for r in subset if r['utc_day'] == day]
                daily[f'{hours}h/{group}/{day}'] = {f: stats(selected, f) for f in fields}
    output = dict(candidate_id=facts['candidate_id'], captured_at=datetime.now(timezone.utc).isoformat(),
                  protocol_sha256=PROTOCOL_SHA, facts_sha256=sha(facts_path), price_manifest_sha256=sha(prices_path),
                  implementation_sha256=sha(Path(__file__)), price_file_sha256=hashes,
                  funding_file_sha256=funding_files, funding_counts=funding_counts,
                  rows=rows, groups=groups, daily=daily, primary_horizon_hours=1,
                  funding_completeness_verified=False, executable_strategy=False,
                  overlapping_contexts_not_independent_trades=True, runtime_changes=0, financial_writes=0)
    target = STAGE / 'liquidation_causal_contrast_outcomes_20261016_v1.json'
    with target.open('x') as stream:
        json.dump(output, stream, sort_keys=True, indent=2, allow_nan=False)
    print(json.dumps(dict(output=str(target), groups=groups, funding_counts=funding_counts)))


if __name__ == '__main__':
    main()
