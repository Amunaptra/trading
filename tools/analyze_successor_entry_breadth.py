"""Causal market co-movement at frozen entries; descriptive, not an entry gate."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal as D
import hashlib, json
from pathlib import Path
from statistics import median
from tools.read_successor_committed_window import scan

FIVE = 300000


def price(variants, cutoff):
    eligible = [r for r in variants if int(r['received_at_ms']) <= cutoff]
    if not eligible:
        return None, 'MISSING_CAUSAL_RECEIPT'
    values = {D(str(r['close'])) for r in eligible}
    if len(values) != 1:
        return None, 'CONFLICTING_CAUSAL_CLOSE'
    value = values.pop()
    if not value.is_finite() or value <= 0:
        raise ValueError('invalid_close')
    return value, None


def measure(row, observations, lag_minutes=0):
    p = row['pattern']; signal = int(p['signal_close_time']); cutoff = int(p['as_of_ms'])
    if signal > cutoff or signal % FIVE != FIVE-1 or lag_minutes not in (0,5):
        raise ValueError('signal_clock_invalid')
    end = signal-lag_minutes*60000
    sign = D(1 if row['side'] == 'long' else -1) if row['side'] in ('long', 'short') else None
    if sign is None:
        raise ValueError('side_invalid')
    windows = []
    for minutes in (5, 15, 60):
        start = end-minutes*60000; returns = {}; excluded = Counter(); observed = 0
        for symbol, clocks in observations.items():
            if not any(int(r['received_at_ms']) <= cutoff for t in (start,end) for r in clocks.get(t,[])):
                continue
            observed += 1
            a, ra = price(clocks.get(start, []), cutoff)
            b, rb = price(clocks.get(end, []), cutoff)
            if ra or rb:
                excluded[ra or rb] += 1
                continue
            returns[symbol] = (b/a-D(1))*100
        values = list(returns.values()); own = returns.get(row['symbol'])
        market = median(values) if values else None
        peers = [v for s, v in returns.items() if s != row['symbol']]
        windows.append(dict(minutes=minutes, observed_symbol_denominator=observed,
            matched_symbols=len(values), excluded=dict(excluded),
            median_return_pct=str(market) if market is not None else None,
            positive=sum(v>0 for v in values), negative=sum(v<0 for v in values), flat=sum(v==0 for v in values),
            own_return_pct=str(own) if own is not None else None,
            directional_own_return_pct=str(sign*own) if own is not None else None,
            directional_excess_vs_median_pct=str(sign*(own-market)) if own is not None and market is not None else None,
            directional_peer_percentile=str(D(sum(sign*own>sign*v for v in peers))+D(sum(own==v for v in peers))/2)
                if own is not None and peers else None,
            peer_comparison_denominator=len(peers) if own is not None else 0))
        # Percentile is a descriptive rank among available peers, not a threshold.
        if windows[-1]['directional_peer_percentile'] is not None:
            windows[-1]['directional_peer_percentile'] = str(D(windows[-1]['directional_peer_percentile'])/len(peers))
    return dict(candidate=row['candidate'], symbol=row['symbol'], side=row['side'],
                signal_close=signal, measurement_end=end, lag_minutes=lag_minutes,
                receipt_cutoff=cutoff, windows=windows)


def main():
    parser = argparse.ArgumentParser()
    for name in ('root','sources','output'):
        parser.add_argument(name,type=Path)
    a = parser.parse_args()
    if a.output.exists():
        raise ValueError('immutable_output_exists')
    raw = a.sources.read_bytes(); source = json.loads(raw); rows = source['rows']
    if not 1 <= len(rows) <= 512 or len({r['candidate'] for r in rows}) != len(rows):
        raise ValueError('cohort_bound_or_duplicate')
    wanted = {int(r['pattern']['signal_close_time'])-(m+lag)*60000 for r in rows
              for m in (0,5,15,60) for lag in (0,5)}
    observations = defaultdict(lambda: defaultdict(list)); retained = 0
    def visit(event):
        nonlocal retained
        kind = event['kind']
        receipts = [event['receipt']] if kind == 'LIVE_CLOSED_RECEIPT' else event.get('receipts',[]) if kind == 'REST_HISTORY_OBSERVATION' else []
        for r in receipts:
            clock = r.get('close_time')
            if clock not in wanted:
                continue
            if r.get('market_environment') != 'binance_usdm_public' or r.get('closed') is not True or r.get('timeframe') != '5m':
                raise ValueError('foreign_receipt')
            values = [D(str(r[k])) for k in ('open','high','low','close')]
            if not all(v.is_finite() and v > 0 for v in values):
                raise ValueError('invalid_receipt')
            cell = observations[r['symbol']][clock]
            if any(x['source_ref'] == r['source_ref'] for x in cell):
                continue
            if len(cell) >= 16 or retained >= 128000 or len(observations) > 1024:
                raise ValueError('retention_bound')
            cell.append(r); retained += 1
    day = datetime.fromtimestamp(min(wanted)/1000,timezone.utc).date().isoformat()
    proof = scan(a.root/'data_lake/cpc_successor/entry_v2_coverage',day,visit,
                 captured=source['proof']['captured_head'])
    result = dict(rows=[dict(measure(r,observations),previous_closed_bar=measure(r,observations,5),
                            actual_outcome=r['outcome'],actual_net_usdt=r['net']) for r in rows],
        proof=proof,retained_receipts=retained,source_sha256=hashlib.sha256(raw).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        membership_contract='OBSERVED_SYMBOLS_NOT_PROVEN_COMPLETE_EXCHANGE_UNIVERSE',
        population_contract='SELECTED_ACTUAL_COHORT_NOT_UNSELECTED_STRATEGY_VALIDATION',
        freshness_contract='LATEST_CLOSE_IS_RECEIPT_INCOMPLETE_PREVIOUS_CLOSE_IS_5M_OLDER_NOT_FULL_MEMBERSHIP_PROOF',
        economic_validation=False,threshold_search=False,exchange_requests=0,financial_writes=0)
    with a.output.open('x',encoding='utf-8') as f:
        json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps(dict(rows=len(result['rows']),retained=retained,chain_verified=proof['terminal_head_verified'])))


if __name__ == '__main__':
    main()
