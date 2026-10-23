"""Frozen-level entry PRICE paths, never maker-fill or execution PnL claims."""
import argparse
from collections import Counter
from decimal import Decimal as D
import gzip
import hashlib
import json
from pathlib import Path

from tools.analyze_successor_native_geometry_paths import choose, measure as baseline_path
from tools.analyze_successor_selection_paths import INVENTORY_SHA, FIVE

CACHE_SHA = 'dd13f5913a6a11778bc1b6924ee5dd117ca8599034494f9add23e38e6b21842a'
BASELINE_SHA = 'e01128f882e22526a91a42562bb727993584c06a4f038fb028e5b357ce75313b'


def passive_path(candidate, observations):
    p = candidate['result']
    side = candidate['side']
    sign = D(1 if side == 'long' else -1)
    at, cutoff = p['signal_close_time'], p['as_of_ms']
    expiry = p['decision_time']+12*FIVE
    ref, level, stop, target, risk = (D(str(p[k])) for k in
        ('signal_reference', 'frozen_breakout_level', 'stop_price', 'target_price', 'risk_distance'))
    if side not in ('long', 'short') or risk <= 0 or sign*(ref-level) <= 0:
        raise ValueError('original_entry_identity_invalid')
    out = dict(entry_price=str(level), original_reference=str(ref), original_risk=str(risk),
        stop=str(stop), target=str(target), pending_expiry_ms=expiry,
        pending_policy_role='HYPOTHESIS_NOT_V2_SIGNAL_TTL', touch_close_time=None,
        actual_fill_verified=False, original_r_payoff=None, state='UNAVAILABLE')
    if sign*(level-stop) <= 0 or sign*(target-level) <= 0:
        return dict(out, state='INVALID_LEVEL_GEOMETRY')
    if expiry <= cutoff:
        return dict(out, state='NO_VALID_PENDING_WINDOW')
    touched = None
    for t in range(at+FIVE, at+25*FIVE, FIVE):
        if touched is None and t-FIVE+1 >= expiry:
            return dict(out, state='NO_LEVEL_CONTACT_BEFORE_EXPIRY')
        try:
            bar = choose(observations.get(candidate['symbol'], {}).get(t, []), 2**63-1)
        except ValueError as exc:
            return dict(out, state='UNKNOWN_SOURCE', reason=str(exc))
        op, hi, lo = (D(bar[k]) for k in ('open', 'high', 'low'))
        if touched is None:
            contact = lo <= level if sign > 0 else hi >= level
            if not contact:
                if t >= expiry:
                    return dict(out, state='NO_LEVEL_CONTACT_BEFORE_EXPIRY')
                continue
            if bar['open_time'] < cutoff:
                return dict(out, state='CONTACT_PRE_VISIBLE_AMBIGUOUS', ambiguous_close_time=t)
            if t >= expiry:
                return dict(out, state='CONTACT_EXPIRY_ORDER_UNKNOWN', ambiguous_close_time=t)
            if sign*(op-level) < 0:
                return dict(out, state='OPEN_THROUGH_LIMIT_NOT_FILL', ambiguous_close_time=t)
            touched = t
            out['touch_close_time'] = t
        stop_touch = lo <= stop if sign > 0 else hi >= stop
        target_touch = hi >= target if sign > 0 else lo <= target
        if touched == t and (stop_touch or target_touch):
            return dict(out, state='CONTACT_AND_EXIT_SAME_BAR_UNKNOWN', ambiguous_close_time=t)
        if stop_touch or target_touch:
            if stop_touch and target_touch:
                return dict(out, state='EXIT_DUAL_TOUCH_UNKNOWN', ambiguous_close_time=t)
            if sign*(op-stop) <= 0 or sign*(op-target) >= 0:
                return dict(out, state='EXIT_OPEN_GAP_NOT_FILL', ambiguous_close_time=t)
            price = stop if stop_touch else target
            return dict(out, state='STOP_FIRST' if stop_touch else 'TARGET_FIRST',
                exit_close_time=t, original_r_payoff=str(sign*(price-level)/risk))
    return dict(out, state='CONTACT_NO_EXIT_AT_120M' if touched else 'NO_LEVEL_CONTACT_BEFORE_EXPIRY')


def analyze(controls, observations, old_paths, actual_ids):
    mapped = {r['candidate']: r for r in old_paths}
    identities = {c['candidate_id'] for c in controls}
    if (len(mapped) != len(old_paths) or len(identities) != len(controls)
            or set(mapped) != identities or not actual_ids <= identities):
        raise ValueError('baseline_or_actual_population_identity_mismatch')
    rows = []
    for candidate in controls:
        cid = candidate['candidate_id']
        baseline = baseline_path(candidate, observations)
        if baseline != mapped[cid]['path']:
            raise ValueError('original_baseline_replay_mismatch:' + cid)
        try:
            passive = passive_path(candidate, observations)
        except (ValueError, KeyError) as exc:
            passive = dict(state='UNAVAILABLE', reason=str(exc), original_r_payoff=None)
        state = baseline['state']
        old_r = '2' if state == 'TARGET_FIRST' else '-1' if state == 'STOP_FIRST' else None
        rows.append(dict(candidate=cid, symbol=candidate['symbol'], side=candidate['side'],
            route=candidate['result']['route'], source_state=candidate['result']['status'],
            actual170_member=cid in actual_ids, baseline=baseline, baseline_original_r=old_r,
            passive=passive))
    groups = []
    for population in ('ALL_PATTERNS', 'ACTUAL170_SUBSET'):
        for side, route, source_state in sorted({(r['side'], r['route'], r['source_state']) for r in rows}):
            selected = [r for r in rows if (r['side'], r['route'], r['source_state']) == (side, route, source_state)
                        and (population == 'ALL_PATTERNS' or r['actual170_member'])]
            paired = [r for r in selected if r['baseline_original_r'] is not None
                      and r['passive']['original_r_payoff'] is not None]
            groups.append(dict(population=population, side=side, route=route, source_state=source_state,
                denominator=len(selected), passive_states=dict(Counter(r['passive']['state'] for r in selected)),
                baseline_states_by_passive_state={state: dict(Counter(r['baseline']['state'] for r in selected
                    if r['passive']['state'] == state)) for state in sorted({r['passive']['state'] for r in selected})},
                paired_resolved=len(paired), baseline_paired_r=str(sum((D(r['baseline_original_r']) for r in paired), D(0))),
                passive_paired_original_r=str(sum((D(r['passive']['original_r_payoff']) for r in paired), D(0))),
                unresolved_or_noncontact_excluded_from_paired=len(selected)-len(paired)))
    return dict(rows=rows, groups=groups, runtime_authority='NONE', economic_validation=False,
        actual_limit_fills=False, portfolio_simulated=False, cost_modelled=False,
        original_risk_denominator_preserved=True, pending_lifetime_changed=True,
        financial_writes=0, exchange_requests=0, economic_cure='OPEN')


def main():
    parser = argparse.ArgumentParser()
    for name in ('inventory', 'cache', 'baseline', 'contract', 'output'):
        parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    def read(path, pin):
        if path.stat().st_size > 256*1024**2:
            raise ValueError('derived_input_size_bound')
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != pin:
            raise ValueError('pinned_input_checksum:' + str(path))
        return raw
    inv = json.loads(read(args.inventory, INVENTORY_SHA))
    baseline = json.loads(read(args.baseline, BASELINE_SHA))
    raw = read(args.cache, CACHE_SHA)
    with gzip.GzipFile(fileobj=__import__('io').BytesIO(raw)) as compressed:
        decoded = compressed.read(64*1024**2+1)
    if len(decoded) > 64*1024**2:
        raise ValueError('decompression_size_bound')
    cache = json.loads(decoded)
    if cache['proof']['captured_head'] != inv['proof']['captured_head']:
        raise ValueError('different_frozen_head')
    observations = {s: {int(t): v for t,v in clocks.items()} for s,clocks in cache['observations'].items()}
    controls = [c for c in inv['patterns'] if c['result'].get('pattern_observed') is True]
    actual = {r['candidate'] for r in inv['actual_lineage']}
    if len(controls) != 2286 or len(actual) != 170:
        raise ValueError('complete_population_required')
    result = analyze(controls, observations, baseline['rows'], actual)
    result.update(inventory_sha256=INVENTORY_SHA, cache_sha256=CACHE_SHA, baseline_sha256=BASELINE_SHA,
        contract_sha256=hashlib.sha256(args.contract.read_bytes()).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with args.output.open('x', encoding='utf-8', newline='\n') as output:
        json.dump(result, output, sort_keys=True, indent=2)
    print(json.dumps(dict(count=len(result['rows']), groups=result['groups'])))


if __name__ == '__main__':
    main()
