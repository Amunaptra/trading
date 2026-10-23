"""Pure receipt-aware CPC feature snapshot; no IO, live binding or execution.

Output is a detached JSON-compatible value with content-addressed identity;
callers must treat it as immutable. Membership is 2160 unique completed bars,
not 2160 contiguous bars. Current continuity is checked separately. Candle
close_time is Binance's inclusive millisecond and is the decision cutoff.
"""
from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

import numpy as np
import pandas as pd

from .cpc_demo_decision import RANK_FEATURES
from .cpc_derivative_features import build_derivative_features

VERSION = 'CPCFeatureSnapshotV1'
HOUR = 3_600_000
DAY = 24 * HOUR
ENV = 'binance_usdm_public'
NUMBERS = ('open', 'high', 'low', 'close', 'volume', 'quote_volume', 'trade_count', 'taker_buy_quote')
OFFICIAL_KLINE_ENDPOINT = 'https://fapi.binance.com/fapi/v1/klines'


def _time(value):
    return type(value) is int and value >= 0


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False,
                                    separators=(',', ':')).encode()).hexdigest()


def _plain(value):
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_plain(item) for item in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _numeric(value):
    if type(value) not in (str, int, float):
        raise ValueError('invalid_number')
    try:
        exact = Decimal(str(value))
        number = float(exact)
    except (InvalidOperation, OverflowError):
        raise ValueError('invalid_number') from None
    if not math.isfinite(number) or (exact != 0 and number == 0):
        raise ValueError('invalid_number')
    return number


def _bars(rows, symbol, decision, asof):
    groups, poisoned = {}, set()
    for raw in rows:
        if not isinstance(raw, Mapping):
            continue
        event, receipt = raw.get('close_time'), raw.get('received_at_ms')
        if (_time(receipt) and receipt > asof) or (_time(event) and event > decision):
            continue
        if not _time(event):
            continue
        try:
            start, requested = raw.get('open_time'), raw.get('requested_at_ms')
            if (not _time(receipt) or receipt < event or not _time(requested)
                    or requested > receipt or requested <= event or not _time(start) or start % HOUR
                    or event != start + HOUR - 1 or raw.get('symbol') != symbol
                    or raw.get('schema_version') != 'BinanceUsdmClosedKline1hV1'
                    or raw.get('timeframe') != '1h' or raw.get('closed') is not True
                    or raw.get('market_environment') != ENV
                    or not isinstance(raw.get('source_ref'), str) or not raw['source_ref'].strip()):
                raise ValueError('invalid_bar')
            values = {name: _numeric(raw.get(name)) for name in NUMBERS}
            if (min(values[name] for name in ('open', 'high', 'low', 'close')) <= 0
                    or values['low'] > min(values['open'], values['close'])
                    or values['high'] < max(values['open'], values['close'])
                    or min(values[name] for name in NUMBERS[4:]) < 0
                    or values['taker_buy_quote'] > values['quote_volume']
                    or not values['trade_count'].is_integer()):
                raise ValueError('invalid_bar')
            official_rest = (raw.get('endpoint') == OFFICIAL_KLINE_ENDPOINT
                             and raw.get('source') == OFFICIAL_KLINE_ENDPOINT)
            row = dict(values, open_time=start, close_time=event, received_at_ms=receipt,
                       source_ref=raw['source_ref'], official_rest=official_rest)
            groups.setdefault(event, []).append(row)
        except (ValueError, TypeError):
            poisoned.add(event)
    chosen = []
    for event, candidates in sorted(groups.items()):
        distinct = {tuple(row[name] for name in NUMBERS) for row in candidates}
        if len(distinct) != 1:
            # Binance's official closed-kline REST representation can settle
            # the close and cumulative fields for a short period after close.
            # A legitimate later observation cannot change the open, contract
            # the observed high/low range, or reduce cumulative fields.  Keep
            # receipt order unique so two disagreeing observations at the same
            # knowledge time remain ambiguous and therefore poisoned.
            ordered = sorted(candidates, key=lambda row: (row['received_at_ms'], row['source_ref']))
            receipts = [row['received_at_ms'] for row in ordered]
            same_open = len({row['open'] for row in ordered}) == 1
            expanding_range = all(
                ordered[index]['high'] >= ordered[index-1]['high']
                and ordered[index]['low'] <= ordered[index-1]['low']
                for index in range(1, len(ordered))
            )
            cumulative = ('volume', 'quote_volume', 'trade_count', 'taker_buy_quote')
            monotonic = all(
                all(ordered[index][name] >= ordered[index-1][name]
                    for index in range(1, len(ordered)))
                for name in cumulative
            )
            unique_receipts = len(set(receipts)) == len(receipts)
            # Binance can publish a slightly corrected final REST candle after
            # the first close observation, including a downward cumulative
            # adjustment. Accept that narrower case only when every revision
            # comes from the exact official endpoint and the immutable price
            # envelope (open/high/low) is identical. Arbitrary/local sources,
            # same-time disagreement, open changes and range changes still
            # fail closed. The latest record visible at ``asof`` is selected.
            official_stable_envelope = (
                all(row['official_rest'] for row in ordered)
                and len({row['high'] for row in ordered}) == 1
                and len({row['low'] for row in ordered}) == 1
            )
            accepted_settlement = (
                same_open and unique_receipts
                and ((expanding_range and monotonic) or official_stable_envelope)
            )
            if not accepted_settlement:
                poisoned.add(event)
        if event not in poisoned:
            # Identical observations use first-known evidence; a valid
            # settlement revision uses the latest, most complete observation.
            chosen.append((max if len(distinct) != 1 else min)(
                candidates, key=lambda row: (row['received_at_ms'], row['source_ref'])))
    return chosen, sorted(poisoned)


def _regular(frame, count):
    return len(frame) >= count and bool(frame['open_time'].tail(count).diff().iloc[1:].eq(HOUR).all())


def _liquidity_history(candles, conflicts, decision_time):
    """Return causal fixed-core liquidity evidence from 30 rolling 24h blocks."""
    window_end = decision_time + 1
    window_start = window_end - 30 * DAY
    frame = pd.DataFrame([
        candle for candle in candles
        if window_start <= candle['open_time'] < window_end
    ])
    expected = 30 * 24
    history_continuous = (
        len(frame) == expected
        and int(frame.iloc[0]['open_time']) == window_start
        and int(frame.iloc[-1]['close_time']) == decision_time
        and bool(frame['open_time'].diff().iloc[1:].eq(HOUR).all())
        and not any(window_start <= event <= decision_time for event in conflicts)
    )
    recent_start = window_end - 7 * DAY
    recent = frame[frame['open_time'] >= recent_start] if not frame.empty else frame
    coverage = len(recent) / (7 * 24)
    median_daily_quote = None
    if history_continuous:
        daily = np.asarray(frame['quote_volume'], dtype=float).reshape(30, 24).sum(axis=1)
        median_daily_quote = float(np.median(daily))
    return history_continuous, coverage, median_daily_quote


def _z(series):
    prior = series.shift(1)
    return (series - prior.rolling(48, min_periods=32).mean()) / prior.rolling(48, min_periods=32).std(ddof=0).replace(0, np.nan)


def _ema_seeded(values, period):
    values = [float(value) for value in values]
    if len(values) < period:
        return None
    result = sum(values[:period]) / period
    alpha = 2.0 / (period + 1.0)
    for value in values[period:]:
        result = alpha * value + (1.0 - alpha) * result
    return result


def _rsi_simple(values, period=14):
    values = [float(value) for value in values]
    if len(values) < period + 1:
        return None
    changes = [right - left for left, right in zip(values, values[1:])][-period:]
    gain = sum(max(change, 0.0) for change in changes) / period
    loss = sum(max(-change, 0.0) for change in changes) / period
    return 100.0 if loss == 0 else 100.0 - 100.0 / (1.0 + gain / loss)


def _trend_age(values, direction):
    values = [float(value) for value in values]
    age = 0
    for left, right in reversed(list(zip(values, values[1:]))):
        if direction * (right - left) <= 0:
            break
        age += 1
    return age


def _momentum_acceleration(values):
    values = [float(value) for value in values]
    if len(values) < 5:
        return None
    current = np.log(values[-1] / values[-2])
    prior = [np.log(values[index] / values[index - 1])
             for index in range(len(values) - 4, len(values) - 1)]
    return current - sum(prior) / len(prior)


def _rank(series):
    defined = series.dropna().astype('float64')
    if len(defined) < 50:
        return pd.Series(np.nan, index=series.index)
    clipped = series.clip(defined.quantile(.01, interpolation='linear'),
                          defined.quantile(.99, interpolation='linear'))
    return 2 * (clipped.rank(method='average') - (len(defined) + 1) / 2) / (len(defined) - 1)


def _provenance(rows, event, *, membership_count=None, membership_ref=None):
    return {'ref': membership_ref or _hash(rows), 'event_time_ms': event,
            'knowledge_time_ms': max(row['received_at_ms'] for row in rows),
            'quality': 'VALID', 'dependency_count': membership_count or len(rows)}


def _membership(mapping, symbol, candles, conflicts):
    note = getattr(mapping, 'note_resolution', None)
    count = getattr(mapping, 'membership_count', None)
    reference = getattr(mapping, 'membership_ref', None)
    if callable(note) and callable(count) and callable(reference):
        note(symbol, candles, conflicts)
        return count(symbol), reference(symbol)
    return len(candles), _hash(candles)


def _public_derivatives(rows):
    # Preserve bad keys so the adapter poisons them, rather than falling back.
    return [dict(row, schema_version='INVALID_SOURCE_ENVIRONMENT')
            if isinstance(row, Mapping) and row.get('market_environment') != ENV
            else row for row in rows]


def build_snapshot(bars_by_symbol: Mapping, oi_rows, funding_rows, *, universe: dict,
                   decision_time: int, as_of_ms: int) -> dict:
    """Build one snapshot using only visible public observations; no mutation.

    Invalid universe/cutoffs raise ValueError. Missing features remain None.
    All membership/source/rank contributors participate in snapshot identity.
    Conflicted candle history excludes the symbol's features without fallback.
    """
    if not _time(decision_time) or not _time(as_of_ms) or as_of_ms < decision_time:
        raise ValueError('invalid_cutoffs')
    symbols = universe.get('symbols')
    if (universe.get('schema_version') != 'SharedPublicUniverseV1'
            or universe.get('market_environment') != ENV
            or not _time(universe.get('received_at_ms')) or universe['received_at_ms'] > as_of_ms
            or not isinstance(universe.get('source_ref'), str) or not universe['source_ref'].strip()
            or not isinstance(symbols, (list, tuple))
            or any(not isinstance(s, str) or not s or s != s.strip().upper() for s in symbols)
            or len(set(symbols)) != len(symbols)):
        raise ValueError('invalid_or_unknown_universe')
    # The input may be a lazy SQLite mapping. Keep only one symbol's history
    # plus BTC in memory, never a million-row all-universe copy on the NAS.
    btc_candles, btc_conflicts = _bars(bars_by_symbol.get('BTCUSDT', []), 'BTCUSDT', decision_time, as_of_ms)
    btc_membership_count, btc_membership_ref = _membership(
        bars_by_symbol, 'BTCUSDT', btc_candles, btc_conflicts)
    btc = pd.DataFrame(btc_candles[-13:])
    btc_conflict = any(event >= decision_time-12*HOUR for event in btc_conflicts)
    btc_ok = len(btc) >= 13 and not btc_conflict and int(btc.iloc[-1]['close_time']) == decision_time
    btc_return = np.log(btc.iloc[-1]['close'] / btc.iloc[-13]['close']) if btc_ok else np.nan
    btc_provenance = _provenance(
        btc_candles, decision_time, membership_count=btc_membership_count,
        membership_ref=btc_membership_ref) if btc_ok else None
    bar_provenance = {'BTCUSDT': {'content_hash': btc_membership_ref,
                                  'validated_event_count': btc_membership_count,
                                  'conflicts': btc_conflicts}}
    derivatives = build_derivative_features(_public_derivatives(oi_rows), _public_derivatives(funding_rows),
                                           decision_time=decision_time, as_of_ms=as_of_ms)
    derivative_by = {row['symbol']: row for row in derivatives['rows']}
    output, diagnostics = [], []
    for symbol in sorted(symbols):
        if symbol == 'BTCUSDT':
            candles, conflicts = btc_candles, btc_conflicts
        else:
            candles, conflicts = _bars(bars_by_symbol.get(symbol, []), symbol, decision_time, as_of_ms)
        membership_count, membership_ref = _membership(
            bars_by_symbol, symbol, candles, conflicts)
        bar_provenance[symbol] = {'content_hash': membership_ref,
                                  'validated_event_count': membership_count,
                                  'conflicts': conflicts}
        if membership_count < 2160:
            diagnostics.append({'symbol': symbol, 'reason': 'membership_warmup',
                                'closed_bars': membership_count})
            continue
        row = {'symbol': symbol, 'decision_time': decision_time, 'quality': 'VALID', 'source_refs': {}}
        liquidity_continuous, liquidity_coverage, liquidity_median = _liquidity_history(
            candles, conflicts, decision_time)
        row.update(
            liquidity_history_continuous_30d=bool(liquidity_continuous),
            liquidity_coverage_7d=float(liquidity_coverage),
            liquidity_median_daily_quote_30d=liquidity_median,
        )
        # All numerical dependencies fit within 49 bars. Membership and its
        # full source provenance above still cover 2160 unique observations.
        frame = pd.DataFrame(candles[-49:])
        current_conflict = any(event >= candles[-49]['close_time'] for event in conflicts)
        usable = not current_conflict and candles[-1]['close_time'] == decision_time
        if usable:
            close = frame['close']
            for horizon in (4, 12, 24):
                row[f'return_{horizon}'] = np.log(close.iloc[-1] / close.iloc[-1-horizon])
            previous = close.shift(1)
            tr = pd.concat([frame['high']-frame['low'], (frame['high']-previous).abs(),
                            (frame['low']-previous).abs()], axis=1).max(axis=1)
            qlog = np.log1p(frame['quote_volume'])
            taker = (2 * frame['taker_buy_quote'] / frame['quote_volume'].replace(0, np.nan)-1).clip(-1, 1)
            atr14 = tr.rolling(14, min_periods=14).mean().iloc[-1]
            # Keep the decision candle out of the baseline used to decide
            # whether that same candle is already an outsized impulse.  Using
            # atr14 here would let a large signal candle inflate its own
            # denominator and hide the very extension we need to detect.
            pre_decision_atr14 = tr.shift(1).rolling(14, min_periods=14).mean().iloc[-1]
            ema20 = _ema_seeded(close.tolist(), 20)
            last_range = frame['high'].iloc[-1] - frame['low'].iloc[-1]
            close_location = ((close.iloc[-1] - frame['low'].iloc[-1]) / last_range
                              if last_range > 0 else None)
            row.update(close=close.iloc[-1], atr14=atr14,
                       pre_decision_atr14=pre_decision_atr14,
                       decision_candle_open=frame['open'].iloc[-1],
                       decision_candle_high=frame['high'].iloc[-1],
                       decision_candle_low=frame['low'].iloc[-1],
                       rsi14=_rsi_simple(close.tolist()), ema20=ema20,
                       ema20_atr_extension=((close.iloc[-1] - ema20) / atr14
                                            if ema20 is not None and atr14 > 0 else None),
                       momentum_acceleration_1h_vs_prior3=(
                           _momentum_acceleration(close.tolist())),
                       trend_age_up=_trend_age(close.tolist(), 1),
                       trend_age_down=_trend_age(close.tolist(), -1),
                       decision_candle_close_location=close_location,
                       quote_volume=frame['quote_volume'].iloc[-1], quote_volume_log=qlog.iloc[-1],
                       quote_volume_z48=_z(qlog).iloc[-1], trade_count_z48=_z(np.log1p(frame['trade_count'])).iloc[-1],
                       taker_imbalance=taker.iloc[-1], taker_imbalance_change=taker.iloc[-1]-taker.iloc[-5],
                       relative_btc_12=row['return_12']-btc_return)
            row.update({f'regular_{n}': _regular(frame, n) for n in (5, 25, 49)})
            row['source_refs']['closed_1h'] = _provenance(
                candles, decision_time, membership_count=membership_count,
                membership_ref=membership_ref)
        else:
            diagnostics.append({'symbol': symbol, 'reason': 'candle_conflict_or_missing_decision_bar'})
            row['quality'] = 'UNAVAILABLE'
        row.update(btc_exact_bar=bool(btc_ok), btc_regular_13=bool(btc_ok and _regular(btc, 13)))
        if btc_ok:
            row['source_refs']['btc_1h'] = dict(btc_provenance)
        derivative = derivative_by.get(symbol, {})
        row.update({key: derivative.get(key) for key in ('oi_change_6h', 'oi_change_6h_z30',
                   'oi_regular_6h', 'oi_asof_age_ms', 'funding_z30',
                   'funding_rate_current', 'funding_quality', 'funding_quality_version',
                   'funding_prior_defined_count', 'funding_asof_age_ms')})
        row['source_refs'].update(derivative.get('source_refs', {}))
        output.append(row)
    panel = pd.DataFrame(output)
    counts = {name: 0 for name in RANK_FEATURES}
    if output:
        for name in ('return_4', 'return_12', 'return_24', *RANK_FEATURES):
            if name not in panel:
                panel[name] = np.nan
        panel['multi_horizon_momentum'] = panel[['return_4', 'return_12', 'return_24']].mean(axis=1, skipna=False)
        panel['relative_universe_12'] = panel['return_12'] - panel['return_12'].median()
        liquidity = pd.to_numeric(
            panel['liquidity_median_daily_quote_30d'], errors='coerce'
        ).replace([np.inf, -np.inf], np.nan)
        panel['liquidity_rank_30d'] = liquidity.rank(
            method='min', ascending=False, pct=True)
        panel['liquidity_eligible'] = (
            panel['liquidity_history_continuous_30d'].eq(True)
            & panel['liquidity_coverage_7d'].ge(.99)
            & liquidity.ge(10_000_000)
            & panel['liquidity_rank_30d'].le(.75)
        )
        for name in RANK_FEATURES:
            values = pd.to_numeric(panel[name], errors='coerce').replace([np.inf, -np.inf], np.nan)
            counts[name] = int(values.notna().sum())
            panel[f'{name}_rank'] = _rank(values)
        output = _plain(panel.to_dict(orient='records'))
        for row in output:
            for key in ('oi_asof_age_ms', 'funding_asof_age_ms'):
                if row.get(key) is not None:
                    row[key] = int(row[key])
    provenance = {'universe': {k: universe[k] for k in ('schema_version', 'market_environment', 'received_at_ms', 'source_ref')},
                  'symbols': sorted(symbols), 'bars': bar_provenance,
                  'derivatives': derivatives['rows']}
    result = {'version': VERSION, 'as_of_ms': as_of_ms, 'decision_time': decision_time,
              'universe_count': len(output), 'feature_counts': counts, 'rows': output,
              'diagnostics': diagnostics, 'market_environment': ENV}
    result['snapshot_id'] = _hash({'snapshot': result, 'provenance': provenance})
    return result
