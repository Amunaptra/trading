"""Public settled funding for hypothetical fixed-quantity exposure, no HTTP.

The original price outcome is immutable. Missing evidence is never zero cost.
Schedule coverage is frozen before marks enter the cold archive.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

AUTHORITY = dict(runtime_authority='NONE', execution_authority='NONE', eligible_for_execution=False)
BOUNDARY_MS = 15_000
ENDPOINT = 'https://fapi.binance.com/fapi/v1/fundingRate'


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def freeze_basis(snapshot, outcome, events, *, gap_ms=5000):
    basis = dict(schema_version='CPCSuccessorFundingBasisV1', snapshot_id=snapshot['snapshot_id'],
                 status='UNAVAILABLE', **AUTHORITY)
    try:
        start, end = snapshot['evidence_frozen_at_ms'], outcome['closed_at_ms']
        if outcome['status'] != 'CLOSED' or end <= start:
            raise ValueError('funding_closed_interval_invalid')
        # History receipts alone cannot prove absence of a just-settled charge.
        # The same stream must cover the entry ambiguity window as well.
        path = [e for e in events if start-BOUNDARY_MS-gap_ms < e['event_time_ms'] <= end]
        if not path or path[0]['event_time_ms'] > start-BOUNDARY_MS:
            raise ValueError('funding_pre_entry_schedule_coverage_missing')
        if not path or end-path[-1]['event_time_ms'] > gap_ms:
            raise ValueError('funding_path_missing')
        previous, scheduled = path[0]['event_time_ms']-1, set()
        for row in path:
            at, nxt = row['event_time_ms'], row.get('next_funding_ms')
            if not 0 < at-previous <= gap_ms:
                raise ValueError('funding_path_gap')
            if type(nxt) is not int or nxt < at-gap_ms:
                raise ValueError('funding_schedule_missing_or_stale')
            scheduled.add(nxt)
            previous = at
        if any(abs(t-start) <= BOUNDARY_MS or abs(t-end) <= BOUNDARY_MS for t in scheduled):
            raise ValueError('funding_boundary_ambiguous')
        basis.update(status='READY', entry_at_ms=start, closed_at_ms=end,
            expected_settlements=sorted(t for t in scheduled if start < t < end),
            observed_schedule_count=len(scheduled), events_observed=len(path),
            coverage='CONTIGUOUS_CAPTURED_NEXT_FUNDING_SCHEDULE', boundary_guard_ms=BOUNDARY_MS)
    except (ValueError, KeyError, TypeError) as exc:
        basis['reason_codes'] = [str(exc)]
    return basis


def _raw_record(root: Path, cached, *, byte_limit=1_048_576):
    symbol = cached['symbol']
    if not symbol.isalnum() or symbol != symbol.upper():
        raise ValueError('funding_symbol_invalid')
    day = datetime.fromtimestamp(cached['received_at_ms']/1000, timezone.utc).strftime('%Y-%m-%d')
    path = root / 'data_lake/market_state/binance_usdm/funding_settlements' / ('date='+day) / ('symbol='+symbol) / 'observations.jsonl'
    with path.open('rb') as handle:
        size = handle.seek(0, 2)
        handle.seek(max(0, size-byte_limit))
        if size > byte_limit:
            handle.readline()  # drop only the bounded partial first record
        lines = handle.read(byte_limit).splitlines()
    for line in reversed(lines):
        envelope = json.loads(line)
        record = envelope.get('record', {})
        if record.get('source_ref') != cached['source_ref']:
            continue
        signed = {k: envelope[k] for k in ('record', 'previous_hash', 'sequence')}
        if hashlib.sha256(_canonical(signed)).hexdigest() != envelope['record_hash']:
            raise ValueError('funding_receipt_hash_invalid')
        raw = record['raw_payload']
        source = {'source': ENDPOINT, 'symbol': symbol, 'payload': raw}
        if hashlib.sha256(_canonical(source)).hexdigest() != cached['source_ref']:
            raise ValueError('funding_source_ref_invalid')
        if any(record.get(k) != cached.get(k) for k in ('symbol', 'timestamp', 'funding_rate', 'source_ref')):
            raise ValueError('funding_cache_receipt_mismatch')
        if raw.get('rateType', 'Regular') != 'Regular' or raw.get('symbol') != symbol or raw.get('fundingTime') != cached['timestamp']:
            raise ValueError('funding_settlement_identity_invalid')
        rate, mark = float(raw['fundingRate']), float(raw['markPrice'])
        if not math.isfinite(rate) or not math.isfinite(mark) or mark <= 0 or rate != float(cached['funding_rate']):
            raise ValueError('funding_settlement_values_invalid')
        return dict(timestamp=cached['timestamp'], rate=rate, mark_price=mark, source_ref=cached['source_ref'])
    raise ValueError('funding_receipt_not_in_bounded_tail')


def settlements(root, symbol, start, end, *, as_of_ms):
    """Read bounded cache, then only exact receipt-date tails. Never full history."""
    uri = (root / 'data_lake/cache/shared_public_market.sqlite').resolve().as_uri()+'?mode=ro'
    with closing(sqlite3.connect(uri, uri=True)) as db:
        rows = db.execute('SELECT payload FROM observations WHERE kind=? AND symbol=? AND event>=? AND event<=? '
                          'ORDER BY event DESC LIMIT 129', ('funding', symbol, start-86_400_000, end+BOUNDARY_MS)).fetchall()
    if len(rows) > 128:
        raise ValueError('funding_cache_resource_bound')
    records = {}
    for payload, in rows:
        row = json.loads(payload)
        if row['received_at_ms'] > as_of_ms:
            continue
        stamp = row['timestamp']
        # Verify at most 32 distinct actual settlements (24h minimum-frequency scope).
        if stamp in records:
            if float(row['funding_rate']) != records[stamp]['rate']:
                raise ValueError('funding_conflicting_settlement')
            if row['source_ref'] != records[stamp]['source_ref']:
                verified = _raw_record(root, row)
                if verified['mark_price'] != records[stamp]['mark_price']:
                    raise ValueError('funding_conflicting_settlement')
            continue
        if len(records) >= 32:
            raise ValueError('funding_settlement_resource_bound')
        records[stamp] = _raw_record(root, row)
    return sorted(records.values(), key=lambda r: r['timestamp'])


def label_funding(snapshot, outcome, basis, actual):
    result = dict(schema_version='CPCSuccessorFundingLabelV1', snapshot_id=snapshot['snapshot_id'],
                  status='UNAVAILABLE', economic_label='PUBLIC_SETTLEMENT_HYPOTHETICAL_EXPOSURE', **AUTHORITY)
    try:
        if basis['status'] != 'READY' or basis['snapshot_id'] != snapshot['snapshot_id'] or outcome['snapshot_id'] != snapshot['snapshot_id']:
            raise ValueError('funding_basis_unavailable_or_mismatch')
        start, end = basis['entry_at_ms'], basis['closed_at_ms']
        if not any(r['timestamp'] < start-BOUNDARY_MS for r in actual):
            raise ValueError('funding_pre_entry_boundary_evidence_missing')
        if any(abs(r['timestamp']-start) <= BOUNDARY_MS or abs(r['timestamp']-end) <= BOUNDARY_MS for r in actual):
            raise ValueError('funding_boundary_ambiguous')
        occupied = [r for r in actual if start < r['timestamp'] < end]
        expected = basis['expected_settlements']
        if len(occupied) != len(expected) or any(sum(abs(r['timestamp']-t) <= 1000 for r in occupied) != 1 for t in expected):
            raise ValueError('funding_settlement_coverage_missing_or_conflicting')
        risk = float(snapshot['movement']['risk_distance'])
        side = snapshot['side']
        if side not in ('long', 'short') or not math.isfinite(risk) or risk <= 0:
            raise ValueError('funding_geometry_invalid')
        cost = (1 if side == 'long' else -1) * sum(r['rate']*r['mark_price'] for r in occupied)/risk
        net = float(outcome['estimated_net_r_ex_funding'])-cost
        if not math.isfinite(cost) or not math.isfinite(net):
            raise ValueError('funding_economics_invalid')
        result.update(status='COMPLETE', funding_cost_r=cost, estimated_net_r_including_funding=net,
                      settlements=occupied, settlement_count=len(occupied), coverage=basis['coverage'],
                      zero_cost_proven_by_schedule=not occupied, boundary_guard_ms=BOUNDARY_MS)
    except (ValueError, KeyError, TypeError) as exc:
        result['reason_codes'] = [str(exc)]
    return result


def attach_pending(root, ledger, *, as_of_ms, limit=12):
    """Chronological rotating cursor prevents unavailable old rows starving new ones."""
    report = dict(schema_version='CPCSuccessorFundingStatusV1', updated_at_ms=as_of_ms,
                  complete_inserted=0, evaluated=0, diagnostics=[], exchange_requests=0, exchange_writes=0, **AUTHORITY)
    cursor_path = root / 'research_lab/runtime/cpc_successor_funding_cursor.json'
    cursor = json.loads(cursor_path.read_text()).get('after', '') if cursor_path.exists() else ''
    query = ('SELECT s.payload_json,o.payload_json,b.payload_json,s.snapshot_id FROM snapshots s JOIN outcomes o '
             'ON o.snapshot_id=s.snapshot_id LEFT JOIN funding_basis b ON b.snapshot_id=s.snapshot_id '
             'LEFT JOIN funding_labels f ON f.snapshot_id=s.snapshot_id WHERE o.status="CLOSED" '
             'AND f.snapshot_id IS NULL AND s.snapshot_id>? ORDER BY s.snapshot_id LIMIT ?')
    with closing(ledger._connect()) as db:
        rows = db.execute(query, (cursor, limit)).fetchall()
        if not rows:
            rows = db.execute(query, ('', limit)).fetchall()
    for snap, out, basis, identity in rows:
        report['evaluated'] += 1
        try:
            snapshot, outcome = json.loads(snap), json.loads(out)
            if basis is None:
                raise ValueError('funding_basis_missing_legacy_outcome')
            basis = json.loads(basis)
            if basis['status'] != 'READY':
                raise ValueError(';'.join(basis.get('reason_codes', ['funding_basis_unavailable'])))
            actual = settlements(root, snapshot['symbol'], basis['entry_at_ms'], basis['closed_at_ms'], as_of_ms=as_of_ms)
            result = label_funding(snapshot, outcome, basis, actual)
            if result['status'] == 'COMPLETE':
                report['complete_inserted'] += ledger.append_funding(result) == 'INSERTED'
            else:
                report['diagnostics'].append(dict(snapshot_id=identity, reasons=result['reason_codes']))
        except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as exc:
            report['diagnostics'].append(dict(snapshot_id=identity, reason=str(exc)))
    from .run_structure_sweep import _atomic_json
    _atomic_json(cursor_path, {'after': rows[-1][3] if rows else ''})
    with closing(ledger._connect()) as db:
        report['complete_total'] = db.execute('SELECT COUNT(*) FROM funding_labels').fetchone()[0]
    report['health_state'] = 'WAITING_EVIDENCE' if report['diagnostics'] else 'HEALTHY' if rows else 'IDLE_NO_CLOSED_OUTCOMES'
    return report
