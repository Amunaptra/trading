"""Immutable paired price-path diagnostic; no orders, network or live inputs."""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from decimal import Decimal as D
from pathlib import Path

FAILURE_SHA = '97b6977f99ffc3883c5ebe1d303875556815f62ac161894734a4dd3b2f074b8c'
HORIZONS = ('120', '1440')
PAYOFF = {'STOP_FIRST': D(-1), 'TARGET_FIRST': D(2)}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def identity(c):
    return hashlib.sha256(json.dumps([c[k] for k in
        ('symbol', 'side', 'decision_time', 'signal_close_time')],
        separators=(',', ':')).encode()).hexdigest()


def exit_policy(c, e):
    """Action uses only failure-time information, never later baseline outcomes."""
    if e['status'] in ('NO_FAILURE_WITHIN_BOUND', 'RIGHT_CENSORED_BEFORE_FAILURE'):
        return 'UNCHANGED_ORIGINAL', None
    if e['status'] != 'FAILURE_OBSERVED':
        return 'UNKNOWN_SOURCE', None
    touch = e['original_touch_by_failure_close']['state']
    if touch in PAYOFF:
        return 'ALREADY_' + touch, PAYOFF[touch]
    if touch == 'SAME_BAR_BOTH_AMBIGUOUS':
        return 'AMBIGUOUS_PREEXIT_TOUCH', None
    if touch != 'NO_ORIGINAL_TOUCH_YET':
        raise ValueError('unknown_touch_state')
    sign = D(1 if c['side'] == 'long' else -1)
    entry, stop = D(str(c['reference'])), D(str(c['stop']))
    risk = sign * (entry - stop)
    if risk <= 0:
        raise ValueError('invalid_original_risk')
    return 'CLOSED_SOURCE_INVALIDATION_EXIT', sign * (D(e['entry']) - entry) / risk


def pair(c, e, horizon):
    state, payoff = exit_policy(c, e)
    original_state = c['paths'][horizon]
    baseline = PAYOFF.get(original_state)
    if state == 'UNCHANGED_ORIGINAL':
        payoff = baseline
    # A previously touched barrier must agree with the longer native path.
    if state.startswith('ALREADY_') and original_state != state[len('ALREADY_'):]:
        state, payoff = 'UNKNOWN_SOURCE_TOUCH_CONFLICT', None
    return dict(candidate_id=identity(c), symbol=c['symbol'], side=c['side'],
        route=c['route'], month=e['month'], horizon_minutes=int(horizon),
        original_state=original_state, policy_state=state,
        original_r=str(baseline) if baseline is not None else None,
        policy_r=str(payoff) if payoff is not None else None,
        paired_delta_r=str(payoff-baseline) if payoff is not None and baseline is not None else None,
        failure_close=e.get('failure_close'), original_entry=c['reference'],
        original_stop=c['stop'], original_target=c['target'],
        hypothetical_exit=e.get('entry') if state == 'CLOSED_SOURCE_INVALIDATION_EXIT' else None)


def summarize(rows):
    groups = defaultdict(list)
    for r in rows:
        for scope, label in (('overall', 'ALL'), ('symbol', r['symbol']),
                             ('month', r['month']), ('route', r['route'])):
            groups[(scope, label, r['side'], r['horizon_minutes'])].append(r)
    out = []
    for key, values in sorted(groups.items()):
        paired = [r for r in values if r['paired_delta_r'] is not None]
        early = [r for r in paired if r['policy_state'] == 'CLOSED_SOURCE_INVALIDATION_EXIT']
        stops = [r for r in early if r['original_state'] == 'STOP_FIRST']
        targets = [r for r in early if r['original_state'] == 'TARGET_FIRST']
        total = lambda rs, field: str(sum((D(r[field]) for r in rs), D(0)))
        out.append(dict(scope=key[0], label=key[1], side=key[2], horizon_minutes=key[3],
            denominator=len(values), original_states=dict(Counter(r['original_state'] for r in values)),
            policy_states=dict(Counter(r['policy_state'] for r in values)), paired_resolved=len(paired),
            original_paired_sum_r=total(paired, 'original_r'), policy_paired_sum_r=total(paired, 'policy_r'),
            paired_delta_sum_r=total(paired, 'paired_delta_r'), early_exit_paired=len(early),
            original_stop_early_exit=len(stops), stop_delta_sum_r=total(stops, 'paired_delta_r'),
            original_target_early_exit=len(targets), target_delta_sum_r=total(targets, 'paired_delta_r'),
            early_exit_original_unresolved=sum(r['policy_state']=='CLOSED_SOURCE_INVALIDATION_EXIT'
                and r['original_r'] is None for r in values)))
    return out


def main():
    p = argparse.ArgumentParser()
    for name in ('native', 'native-summary', 'failure', 'contract', 'output'):
        p.add_argument('--'+name, type=Path, required=True)
    a = p.parse_args()
    if a.output.exists():
        raise ValueError('immutable_output_exists')
    if sha(a.failure) != FAILURE_SHA:
        raise ValueError('failure_v2_hash_conflict')
    summary = json.loads(a.native_summary.read_bytes())
    manifest = json.loads((a.native/'manifest.json').read_bytes())
    if sha(a.native/'manifest.json') != summary['manifest_sha256'] or manifest != summary['source_manifest']:
        raise ValueError('native_manifest_conflict')
    if manifest['errors'] or not manifest['all_declared_symbols_completed']:
        raise ValueError('incomplete_manifest')
    failure = json.loads(a.failure.read_bytes())
    if failure['native_summary_sha256'] != sha(a.native_summary):
        raise ValueError('failure_native_summary_conflict')
    events = {e['candidate_id']: e for e in failure['events']}
    if len(events) != len(failure['events']):
        raise ValueError('duplicate_failure_identity')
    candidates, raw_count, proofs = {}, 0, []
    for item in manifest['results']:
        path = a.native/(item['symbol']+'.json')
        if path.stat().st_size > 64*1024**2 or sha(path) != item['sha256']:
            raise ValueError('native_hash_or_bound')
        native = json.loads(path.read_bytes())
        if native['symbol'] != item['symbol'] or len(native['rows']) != item['structural_candidates']:
            raise ValueError('native_population_conflict')
        raw_count += len(native['rows'])
        seen = set()
        for c in sorted(native['rows'], key=lambda r:r['signal_close_time']):
            if c['symbol'] != item['symbol']:
                raise ValueError('foreign_symbol')
            key = (c['symbol'], c['side'], c['decision_time'])
            if key in seen:
                continue
            seen.add(key)
            candidates[identity(c)] = c
        if sha(path) != item['sha256']:
            raise ValueError('native_changed_during_read')
        proofs.append(dict(symbol=item['symbol'], sha256=item['sha256']))
    if (set(candidates) != set(events) or raw_count != summary['raw_observations']
            or len(candidates) != summary['first_eligible_hour_side_observations']):
        raise ValueError('full_population_parity')
    rows = []
    for cid, c in candidates.items():
        e = events[cid]
        if (e['symbol'] != c['symbol'] or e['original_side'] != c['side']
                or e['original_route'] != c['route'] or e['native_paths'] != c['paths']):
            raise ValueError('failure_join_conflict')
        if e['status'] == 'FAILURE_OBSERVED' and not (
                c['signal_close_time'] < e['failure_close'] <= c['signal_close_time']+12*300000):
            raise ValueError('noncausal_failure_clock')
        rows.extend(pair(c, e, h) for h in HORIZONS)
    result = dict(source_denominator=len(candidates), raw_native_observations=raw_count,
        rows=rows, groups=summarize(rows), native_proofs=proofs,
        failure_sha256=sha(a.failure), native_summary_sha256=sha(a.native_summary),
        contract_sha256=sha(a.contract), implementation_sha256=sha(Path(__file__)),
        economic_validation=False, threshold_search=False, exchange_requests=0, financial_writes=0,
        authenticated_fills=False, profit_lock_simulated=False, portfolio_simulated=False,
        caveat='Conditional ideal paired price returns, not net PnL or unconditional expectancy')
    with a.output.open('x', encoding='utf-8') as f:
        json.dump(result, f, indent=2, allow_nan=False)
    print(json.dumps(dict(denominator=len(candidates), sha256=sha(a.output),
        overall=[g for g in result['groups'] if g['scope']=='overall']), indent=2))


if __name__ == '__main__':
    main()
