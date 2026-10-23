"""Bounded cold context recovery for a fixed cohort; zero network/order IO."""
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json


def select_context(variants, row):
    """Match the context available at original evaluation, never last write."""
    causal = [v for v in variants if type(v['receipt_cutoff_ms']) is int
        and v['receipt_cutoff_ms'] <= row['pattern']['as_of_ms']
        and v['structures'][row['side']].get('regime') == row['pattern'].get('regime_context')]
    causal.sort(key=lambda v: v['receipt_cutoff_ms'])
    hashes = {hashlib.sha256(json.dumps({k: v for k, v in c['structures'][row['side']].items()
        if k != 'source_bridge'}, sort_keys=True).encode()).hexdigest() for c in causal}
    return (causal[0] if causal else None), len(hashes) > 1, len(causal)


def main():
    root = Path('/srv/ai-server/trading')
    source = root/'research_lab/reports/successor_natural_loss_evidence_20261009T190445Z.json'
    raw = source.read_bytes()
    cohort = json.loads(raw)['rows']
    wanted = {(r['symbol'], r['pattern']['decision_time']) for r in cohort}
    dates = {datetime.fromtimestamp(at/1000, timezone.utc).strftime('%Y-%m-%d') for _, at in wanted}
    lake = root/'data_lake/cpc_successor/entry_v2_coverage'
    files = sorted(p for date in dates for p in (lake/('date='+date)).glob('segment=*.jsonl'))
    if len(files) > 128:
        raise ValueError('segment_bound')
    found, scanned, kinds = {}, 0, Counter()
    for path in files:
        with path.open('rb') as stream:
            for line in stream:
                scanned += len(line)
                if scanned > 6*1024**3 or len(line) > 16*1024**2:
                    raise ValueError('cold_resource_bound')
                if b'"CONTEXT_FROZEN"' not in line:
                    continue
                event = json.loads(line)
                if event.get('kind') != 'CONTEXT_FROZEN':
                    continue
                key = (event.get('symbol'), event.get('decision_time'))
                if key not in wanted:
                    continue
                structures = event['structures']
                digest = hashlib.sha256(json.dumps(structures, sort_keys=True).encode()).hexdigest()
                kinds['matched_context_records'] += 1
                found.setdefault(key, []).append(dict(symbol=key[0], decision_time=key[1], structures=structures,
                    structures_sha256=digest, receipt_cutoff_ms=event.get('receipt_cutoff_ms'),
                    source_segment=str(path), event_keys=sorted(event)))
    rows = []
    for row in cohort:
        key = (row['symbol'], row['pattern']['decision_time'])
        # Restarted preparation can archive the same hour AFTER this entry.
        # Never let last-write-wins retroactively change its causal context.
        context, conflict, causal_count = select_context(found.get(key, []), row)
        item = dict(candidate=row['candidate'], symbol=row['symbol'], side=row['side'],
            outcome=row['outcome'], net=row['net'], context_present=bool(context),
            conflicting_context=conflict, signal_close=row['signal_close'],
            retained_variants=len(found.get(key, [])), causal_matching_variants=causal_count)
        if context:
            structure = context['structures'][row['side']]
            item.update(context=context, movement=structure.get('movement'), momentum=structure.get('momentum'),
                pattern_regime_matches=structure.get('regime') == row['pattern'].get('regime_context'),
                context_closed_before_signal=structure['source_1h_close'] <= row['signal_close'])
        rows.append(item)
    path = root/'research_lab/reports'/('successor_frozen_contexts_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    proof = dict(source=str(source), source_sha256=hashlib.sha256(raw).hexdigest(), rows=rows,
        bytes_scanned=scanned, files=len(files), context_keys=len(found), wanted_keys=len(wanted),
        conflicts=sum(r['conflicting_context'] for r in rows), counts=dict(kinds), exchange_requests=0, financial_writes=0)
    path.write_text(json.dumps(proof, indent=2), encoding='utf-8')
    print(json.dumps(dict(report=str(path), bytes_scanned=scanned, context_keys=len(found),
        wanted_keys=len(wanted), conflicts=proof['conflicts'], joined=sum(r['context_present'] for r in rows),
        regime_matches=sum(r.get('pattern_regime_matches', False) for r in rows))))


if __name__ == '__main__':
    main()
