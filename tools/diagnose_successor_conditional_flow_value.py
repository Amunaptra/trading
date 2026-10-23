"""One predeclared monthly conditional value probe; never a live signal selector."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path

from tools.analyze_successor_flow_tail_join import join, FLOW_SHA, TAIL_SHA

DAY = 86_400_000
STRESS_BP = 10.0
RIDGE = 1.0


def vector(row):
    f = row['flow_features']
    a, b = f['previous12_quote_balance'], f['signal_quote_balance']
    if a is None or b is None:
        return None
    if isinstance(a, bool) or isinstance(b, bool):
        raise ValueError('boolean_feature')
    a, b = float(a), float(b)
    if not all(math.isfinite(v) and -1 <= v <= 1 for v in (a, b)):
        raise ValueError('flow_balance_invalid')
    return (1.0, a, b, a*b)


def label(row):
    value = row['capped']['r']
    if value is None:
        return None
    r = Decimal(value)
    entry, stop = Decimal(str(row['reference'])), Decimal(str(row['stop']))
    if not r.is_finite() or entry <= 0 or entry == stop:
        raise ValueError('label_geometry_invalid')
    return float(r * abs(entry-stop) / entry * 10000) - STRESS_BP


def solve(matrix, rhs):
    """Pivoted tiny dense system, no external ML runtime dependency."""
    a = [list(row) + [value] for row, value in zip(matrix, rhs)]
    for k in range(len(rhs)):
        pivot = max(range(k, len(rhs)), key=lambda j: abs(a[j][k]))
        a[k], a[pivot] = a[pivot], a[k]
        if abs(a[k][k]) <= 1e-12:
            raise ValueError('singular_model')
        divisor = a[k][k]
        a[k] = [v/divisor for v in a[k]]
        for j in range(len(rhs)):
            if j == k:
                continue
            scale = a[j][k]
            a[j] = [v-scale*w for v, w in zip(a[j], a[k])]
    result = [row[-1] for row in a]
    if not all(math.isfinite(v) for v in result):
        raise ValueError('nonfinite_model')
    return result


def fit(rows):
    if not rows:
        return None
    x = [vector(r) for r in rows]
    y = [label(r) for r in rows]
    if any(v is None for v in x+y):
        raise ValueError('unavailable_training_row')
    matrix = [[math.fsum(v[i]*v[j] for v in x) + (RIDGE if i == j and i else 0)
               for j in range(4)] for i in range(4)]
    rhs = [math.fsum(v[i]*value for v, value in zip(x, y)) for i in range(4)]
    return solve(matrix, rhs)


def month_start(value):
    dt = datetime.fromtimestamp(value/1000, timezone.utc)
    return int(datetime(dt.year, dt.month, 1, tzinfo=timezone.utc).timestamp()*1000)


def key(row):
    return (row['signal_close_time'], row['symbol'], row['side'], row['decision_time'])


def summarize(rows):
    values = [r['observed_stress_bp'] for r in rows if r['observed_stress_bp'] is not None]
    return dict(n=len(rows), known=len(values), unknown=len(rows)-len(values),
        price_event_stress_bp_sum=math.fsum(values),
        price_event_stress_bp_mean=math.fsum(values)/len(values) if values else None,
        capped_states=dict(Counter(r['original_capped_state'] for r in rows)))


def analyze(rows):
    rows = sorted(rows, key=key)
    if len({key(r) for r in rows}) != len(rows):
        raise ValueError('duplicate_opportunity')
    for row in rows:
        clock, end = row['signal_close_time'], row['capped'].get('exit_close_time')
        if row['side'] not in ('long', 'short') or type(clock) is not int:
            raise ValueError('opportunity_identity_invalid')
        if label(row) is not None and (type(end) is not int or not clock <= end <= clock+DAY):
            raise ValueError('label_observation_clock_invalid')
    months = sorted({month_start(r['signal_close_time']) for r in rows})
    models, predictions = [], []
    for month_index, start in enumerate(months):
        month = datetime.fromtimestamp(start/1000, timezone.utc).strftime('%Y-%m')
        for side in ('long', 'short'):
            train = [r for r in rows if r['side'] == side
                and r['signal_close_time'] <= start-DAY
                and r['capped'].get('exit_close_time') is not None
                and r['capped']['exit_close_time'] < start
                and vector(r) is not None and label(r) is not None]
            coeff = fit(train) if month_index >= 2 else None
            models.append(dict(month=month, side=side, prediction_start_ms=start,
                training_count=len(train), training_keys=[key(r) for r in train],
                latest_training_signal=max((r['signal_close_time'] for r in train), default=None),
                latest_training_label=max((r['capped']['exit_close_time'] for r in train), default=None),
                coefficients=coeff,
                state='TRAINING_ONLY_INITIAL_TWO_MONTHS' if month_index < 2 else
                      'TRAINED' if coeff is not None else 'NO_AVAILABLE_TRAINING'))
            for row in rows:
                if row['side'] != side or month_start(row['signal_close_time']) != start:
                    continue
                x = vector(row)
                value = math.fsum(a*b for a,b in zip(coeff, x)) if coeff is not None and x is not None else None
                decision = ('TRAINING_ONLY' if month_index < 2 else
                            'UNAVAILABLE' if value is None else
                            'HYPOTHETICAL_ADMIT' if value > 0 else 'HYPOTHETICAL_REJECT')
                predictions.append(dict(identity=key(row), month=month, side=side,
                    decision=decision, predicted_stress_bp=value,
                    observed_stress_bp=label(row),
                    original_capped_state=row['capped']['state']))
    groups = []
    for scope in ['ALL']+[datetime.fromtimestamp(m/1000, timezone.utc).strftime('%Y-%m') for m in months]:
        for side in ('long', 'short'):
            for decision in ('TRAINING_ONLY', 'UNAVAILABLE', 'HYPOTHETICAL_ADMIT', 'HYPOTHETICAL_REJECT'):
                chosen = [r for r in predictions if r['side'] == side and r['decision'] == decision
                          and (scope == 'ALL' or r['month'] == scope)]
                groups.append(dict(month=scope, side=side, decision=decision, **summarize(chosen)))
    return dict(models=models, predictions=predictions, groups=groups,
        opportunities=len(rows), ridge=RIDGE, stress_cost_bp=STRESS_BP,
        runtime_authority='NONE', economic_validation=False, untouched_holdout=False,
        portfolio_simulated=False, observed_exchange_costs=False, source_receipts_authenticated=False,
        threshold_search=False, exchange_requests=0, financial_writes=0)


def main():
    parser = argparse.ArgumentParser()
    for name in ('flow', 'tail', 'contract', 'output'):
        parser.add_argument('--'+name, type=Path, required=True)
    args = parser.parse_args()
    inputs = {}
    for name, pin in (('flow', FLOW_SHA), ('tail', TAIL_SHA)):
        raw = getattr(args, name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != pin:
            raise ValueError('source_checksum:' + name)
        inputs[name] = json.loads(raw)
    if inputs['flow']['native_manifest_sha256'] != inputs['tail']['baseline_manifest_sha256']:
        raise ValueError('baseline_manifest_mismatch')
    result = analyze(join(inputs['flow']['rows'], inputs['tail']['rows']))
    result.update(flow_sha256=FLOW_SHA, tail_sha256=TAIL_SHA,
        contract_sha256=hashlib.sha256(args.contract.read_bytes()).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with args.output.open('x', encoding='utf-8', newline='\n') as output:
        json.dump(result, output, sort_keys=True, indent=2, allow_nan=False)
    print(json.dumps(dict(opportunities=result['opportunities'],
        groups=[g for g in result['groups'] if g['month']=='ALL'])))


if __name__ == '__main__':
    main()
