#!/usr/bin/env python3
"""Build live, multi-horizon market sentiment advice for V4 execution."""

from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path('/srv/ai-server/trading')
REPORTS = ROOT / 'research_lab' / 'reports'
DASHBOARD_REPORTS = ROOT / 'signal_layer' / 'dashboard' / 'reports'
OUT = REPORTS / 'market_sentiment_advice.json'
DASHBOARD_OUT = DASHBOARD_REPORTS / 'market_sentiment_advice.json'
CACHE_DIR = ROOT / 'research_lab' / 'runtime'
TICKER_CACHE_OUT = CACHE_DIR / 'market_sentiment_ticker_24h_cache.json'
BINANCE_PUBLIC_BASE_URL = os.getenv(
    'MARKET_SENTIMENT_PUBLIC_BASE_URL', 'https://fapi.binance.com'
).rstrip('/')
BINANCE_24H = f'{BINANCE_PUBLIC_BASE_URL}/fapi/v1/ticker/24hr'
FNG_API_URL = 'https://api.alternative.me/fng/?limit=1'
MAJOR_SYMBOLS = {'BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'SOLUSDT', 'XRPUSDT', 'DOGEUSDT'}
HTTP_USER_AGENTS = [
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0 Safari/537.36',
    'stech-v4-research/1.0',
]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except Exception:
        return default


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(path)


def fnum(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == '':
            return default
        return float(value)
    except Exception:
        return default


def fetch_json(url: str, timeout: int = 10, retries: int = 4) -> Any:
    last_exc: Exception | None = None
    for attempt in range(retries):
        headers = {
            'User-Agent': HTTP_USER_AGENTS[min(attempt, len(HTTP_USER_AGENTS) - 1)],
            'Accept': 'application/json,text/plain,*/*',
            'Cache-Control': 'no-cache',
            'Pragma': 'no-cache',
        }
        req = Request(url, headers=headers)
        try:
            with urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except HTTPError as exc:
            last_exc = exc
            if exc.code not in {418, 429, 451, 500, 502, 503, 504} or attempt == retries - 1:
                break
        except URLError as exc:
            last_exc = exc
            if attempt == retries - 1:
                break
        except Exception as exc:
            last_exc = exc
            if attempt == retries - 1:
                break
        time.sleep(min(4.0, 0.6 * (attempt + 1)))
    if last_exc is None:
        raise RuntimeError(f'fetch_failed_without_exception:{url}')
    raise last_exc


def read_ticker_cache(max_age_seconds: int = 6 * 60 * 60) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    payload = read_json(TICKER_CACHE_OUT, {})
    if not isinstance(payload, dict):
        return [], None
    rows = payload.get('rows')
    if not isinstance(rows, list):
        return [], None
    generated_at = str(payload.get('generated_at') or '')
    try:
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(generated_at)).total_seconds()
    except Exception:
        age = None
    meta = {
        'generated_at': generated_at or None,
        'age_seconds': round(age, 3) if age is not None else None,
        'row_count': len(rows),
        'source_url': payload.get('source_url'),
    }
    if age is None or age > max_age_seconds:
        return [], meta
    return rows, meta


def write_ticker_cache(rows: list[dict[str, Any]]) -> None:
    atomic_write_json(
        TICKER_CACHE_OUT,
        {
            'version': 'market_sentiment_ticker_cache_v1',
            'generated_at': now_iso(),
            'source_url': BINANCE_24H,
            'row_count': len(rows),
            'rows': rows,
        },
    )


def active_symbols_from_v4() -> set[str]:
    symbols: set[str] = set()
    for path in [
        ROOT / 'execution_layer_v4' / 'runtime' / 'closed_trades.jsonl',
        ROOT / 'execution_layer_v4' / 'runtime' / 'order_intents.jsonl',
    ]:
        try:
            lines = path.read_text(encoding='utf-8').splitlines()[-500:]
        except FileNotFoundError:
            continue
        for line in lines:
            try:
                row = json.loads(line)
            except Exception:
                continue
            symbol = str(row.get('symbol') or '').upper()
            if symbol.endswith('USDT'):
                symbols.add(symbol)
    return symbols


def summarize_tickers(rows: list[dict[str, Any]], symbols: set[str] | None = None) -> dict[str, Any]:
    filt = []
    for row in rows:
        symbol = str(row.get('symbol') or '')
        if not symbol.endswith('USDT') or '_' in symbol:
            continue
        if symbols is not None and symbol not in symbols:
            continue
        change = fnum(row.get('priceChangePercent'), None)
        quote_volume = fnum(row.get('quoteVolume'), 0.0)
        if change is None or quote_volume <= 0:
            continue
        filt.append({'symbol': symbol, 'change_pct': change, 'quote_volume': quote_volume})
    if not filt:
        return {'symbols': 0}
    changes = [x['change_pct'] for x in filt]
    pos = sum(1 for v in changes if v > 0)
    neg = sum(1 for v in changes if v < 0)
    strong_pos = sum(1 for v in changes if v >= 3)
    strong_neg = sum(1 for v in changes if v <= -3)
    total = len(changes)
    volume_total = sum(x['quote_volume'] for x in filt)
    weighted_avg = sum(x['change_pct'] * x['quote_volume'] for x in filt) / volume_total if volume_total else 0.0
    top_vol = sorted(filt, key=lambda x: x['quote_volume'], reverse=True)[:30]
    top_changes = [x['change_pct'] for x in top_vol]
    top_pos = sum(1 for v in top_changes if v > 0)
    top_neg = sum(1 for v in top_changes if v < 0)
    majors = {x['symbol']: round(x['change_pct'], 4) for x in filt if x['symbol'] in {'BTCUSDT', 'ETHUSDT', 'BNBUSDT', 'SOLUSDT'}}
    return {
        'symbols': total,
        'positive_count': pos,
        'negative_count': neg,
        'positive_pct': round(pos / total * 100, 3),
        'negative_pct': round(neg / total * 100, 3),
        'strong_positive_count': strong_pos,
        'strong_negative_count': strong_neg,
        'avg_change_pct': round(sum(changes) / total, 4),
        'median_change_pct': round(sorted(changes)[total // 2], 4),
        'volume_weighted_change_pct': round(weighted_avg, 4),
        'top_volume_avg_change_pct': round(sum(top_changes) / len(top_changes), 4) if top_changes else None,
        'top_volume_positive_pct': round(top_pos / len(top_changes) * 100, 3) if top_changes else None,
        'top_volume_negative_pct': round(top_neg / len(top_changes) * 100, 3) if top_changes else None,
        'top_volume_symbols': [x['symbol'] for x in top_vol[:10]],
        'major_symbol_change_pct': majors,
    }


def summarize_short_term(symbols: set[str]) -> dict[str, Any]:
    horizons = {'15m': 2, '1h': 5, '2h': 9, '4h': 17}
    changes: dict[str, list[float]] = {name: [] for name in horizons}
    errors: list[str] = []

    def fetch_symbol(symbol: str) -> dict[str, float]:
        values: dict[str, float] = {}
        rows = fetch_json(f'{BINANCE_PUBLIC_BASE_URL}/fapi/v1/klines?symbol={symbol}&interval=15m&limit=18')
        closed = rows[:-1] if isinstance(rows, list) else []
        if len(closed) < 17:
            raise ValueError(f'insufficient_closed_15m_bars:{len(closed)}')
        end = fnum(closed[-1][4], None)
        if not end:
            raise ValueError('invalid_last_closed_price')
        for name, bars in horizons.items():
            start = fnum(closed[-bars][4], None)
            if start:
                values[name] = (end / start - 1.0) * 100.0
        return values

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {pool.submit(fetch_symbol, symbol): symbol for symbol in sorted(symbols)}
        for future in as_completed(futures):
            symbol = futures[future]
            try:
                values = future.result()
                for name, value in values.items():
                    changes[name].append(value)
            except Exception as exc:
                errors.append(f'{symbol}:{exc}')

    result: dict[str, Any] = {
        'requested_symbols': len(symbols),
        'covered_symbols': min((len(values) for values in changes.values()), default=0),
        'coverage_pct': 0.0,
        'errors_count': len(errors),
        'errors_sample': errors[:10],
    }
    if symbols:
        result['coverage_pct'] = round(result['covered_symbols'] / len(symbols) * 100.0, 3)
    for name, values in changes.items():
        total = len(values)
        result[name] = {
            'symbols': total,
            'positive_pct': round(sum(v > 0 for v in values) / total * 100.0, 3) if total else None,
            'negative_pct': round(sum(v < 0 for v in values) / total * 100.0, 3) if total else None,
            'avg_change_pct': round(sum(values) / total, 4) if total else None,
            'median_change_pct': round(sorted(values)[total // 2], 4) if total else None,
        }
    return result


def classify(global_mkt: dict[str, Any], v4_mkt: dict[str, Any], short_term: dict[str, Any], breadth: dict[str, Any], regime: dict[str, Any], v4: dict[str, Any], advice: dict[str, Any], fear_and_greed: dict[str, Any]) -> dict[str, Any]:
    score = 0.0
    reasons: list[str] = []
    execution_context: list[str] = []

    neg_pct = fnum(global_mkt.get('negative_pct'))
    avg_change = fnum(global_mkt.get('avg_change_pct'))
    weighted_change = fnum(global_mkt.get('volume_weighted_change_pct'))
    top_avg = fnum(global_mkt.get('top_volume_avg_change_pct'))
    top_neg_pct = fnum(global_mkt.get('top_volume_negative_pct'))
    v4_neg_pct = fnum(v4_mkt.get('negative_pct'))
    v4_avg = fnum(v4_mkt.get('avg_change_pct'))
    v4_top_avg = fnum(v4_mkt.get('top_volume_avg_change_pct'))
    short_15m = short_term.get('15m') if isinstance(short_term.get('15m'), dict) else {}
    short_1h = short_term.get('1h') if isinstance(short_term.get('1h'), dict) else {}
    short_2h = short_term.get('2h') if isinstance(short_term.get('2h'), dict) else {}
    short_4h = short_term.get('4h') if isinstance(short_term.get('4h'), dict) else {}
    short_15m_pos = fnum(short_15m.get('positive_pct'), 50.0)
    short_1h_pos = fnum(short_1h.get('positive_pct'), 50.0)
    short_2h_pos = fnum(short_2h.get('positive_pct'), 50.0)
    short_4h_pos = fnum(short_4h.get('positive_pct'), 50.0)
    short_15m_avg = fnum(short_15m.get('avg_change_pct'))
    short_1h_avg = fnum(short_1h.get('avg_change_pct'))
    short_2h_avg = fnum(short_2h.get('avg_change_pct'))
    short_4h_avg = fnum(short_4h.get('avg_change_pct'))
    coverage_pct = fnum(short_term.get('coverage_pct'))
    fear_greed_value = fnum(fear_and_greed.get('value'), 50.0)
    fear_greed_usable = fear_and_greed.get('fetch_error') in {None, ''} and fear_and_greed.get('value') is not None
    extreme_fear_recovery = False
    extreme_greed_reversal = False

    if neg_pct >= 58:
        score -= 0.9
        reasons.append('binance_futures_breadth_negative')
    elif neg_pct <= 42:
        score += 0.7
        reasons.append('binance_futures_breadth_positive')

    if avg_change <= -1.0:
        score -= 0.5
        reasons.append('avg_24h_change_negative')
    elif avg_change >= 1.0:
        score += 0.5
        reasons.append('avg_24h_change_positive')

    if weighted_change <= -1.0:
        score -= 0.9
        reasons.append('volume_weighted_market_weak')
    elif weighted_change >= 1.0:
        score += 0.9
        reasons.append('volume_weighted_market_strong')

    if top_avg <= -0.75:
        score -= 0.7
        reasons.append('top_volume_symbols_weak')
    elif top_avg >= 0.75:
        score += 0.7
        reasons.append('top_volume_symbols_strong')

    if top_neg_pct >= 55:
        score -= 0.35
        reasons.append('top_volume_breadth_negative')
    elif top_neg_pct and top_neg_pct <= 35:
        score += 0.25
        reasons.append('top_volume_breadth_positive')

    if v4_mkt.get('symbols', 0) >= 8:
        if v4_neg_pct >= 58:
            score -= 0.35
            reasons.append('v4_universe_negative')
        elif v4_neg_pct <= 42:
            score += 0.25
            reasons.append('v4_universe_positive')
        if v4_avg <= -1.0:
            score -= 0.25
            reasons.append('v4_universe_avg_negative')
        elif v4_avg >= 1.0:
            score += 0.25
            reasons.append('v4_universe_avg_positive')
        if v4_top_avg <= -0.75:
            score -= 0.35
            reasons.append('v4_top_volume_symbols_weak')
        elif v4_top_avg >= 0.75:
            score += 0.35
            reasons.append('v4_top_volume_symbols_strong')

    if coverage_pct < 80:
        reasons.append('short_term_coverage_insufficient')
    else:
        if short_1h_pos <= 30 or short_1h_avg <= -0.5:
            score -= 1.4
            reasons.append('v4_universe_1h_breadth_negative')
        elif short_1h_pos >= 60 and short_1h_avg >= 0.3:
            # Recovery signal: if >=60% of v4 universe positive in last 1h with avg >+0.3%
            # this is a meaningful short-term reversal vs 24h bearish breadth
            score += 1.1
            reasons.append('v4_universe_1h_breadth_positive')
        elif short_1h_pos >= 50 and short_1h_avg >= 0.15:
            # Mild recovery: majority positive with small avg gain
            score += 0.45
            reasons.append('v4_universe_1h_breadth_mild_recovery')
        if short_2h_pos <= 30 or short_2h_avg <= -0.75:
            score -= 1.2
            reasons.append('v4_universe_2h_breadth_negative')
        elif short_2h_pos >= 70 and short_2h_avg >= 0.75:
            score += 0.6
            reasons.append('v4_universe_2h_breadth_positive')
        if short_4h_pos <= 35 or short_4h_avg <= -1.0:
            score -= 0.7
            reasons.append('v4_universe_4h_breadth_negative')
        elif short_4h_pos >= 70 and short_4h_avg >= 1.0:
            score += 0.4
            reasons.append('v4_universe_4h_breadth_positive')

    # Fear & Greed is an exhaustion/regime modifier, never a standalone direction signal.
    # It can reduce late trend chasing only when live short-horizon breadth confirms a turn.
    if fear_greed_usable and coverage_pct >= 80:
        if fear_greed_value <= 25:
            extreme_fear_recovery = (
                (short_15m_pos >= 55 and short_15m_avg >= 0.10)
                or (short_1h_pos >= 50 and short_1h_avg >= 0.05)
            )
            if extreme_fear_recovery:
                score += 0.65
                reasons.append('extreme_fear_short_term_recovery')
            else:
                reasons.append('extreme_fear_bearish_extension_risk')
        elif fear_greed_value >= 75:
            extreme_greed_reversal = (
                (short_15m_pos <= 45 and short_15m_avg <= -0.10)
                or (short_1h_pos <= 50 and short_1h_avg <= -0.05)
            )
            if extreme_greed_reversal:
                score -= 0.65
                reasons.append('extreme_greed_short_term_reversal')
            else:
                reasons.append('extreme_greed_bullish_extension_risk')

    breadth_state = str(breadth.get('breadth_state') or '')
    weak_vs_btc_pct = fnum(breadth.get('weak_vs_btc_pct'))
    if breadth_state in {'broad_bear_pressure', 'bear_pressure_building', 'high_correlation_selloff'}:
        score -= 0.8
        reasons.append(f'research_breadth_{breadth_state}')
    elif breadth_state == 'alt_relative_strength':
        score += 0.8
        reasons.append('research_breadth_alt_relative_strength')
    if weak_vs_btc_pct >= 60:
        score -= 0.8
        reasons.append('research_breadth_many_symbols_weak_vs_btc')

    forecast = str(regime.get('forecast_regime') or regime.get('current_regime') or '')
    if any(x in forecast for x in ['bear', 'risk_off', 'selloff']):
        score -= 0.5
        reasons.append(f'regime_{forecast}')
    elif any(x in forecast for x in ['bull', 'risk_on']):
        score += 0.5
        reasons.append(f'regime_{forecast}')

    headline = v4.get('headline') if isinstance(v4.get('headline'), dict) else {}
    v4_net_pnl = fnum(headline.get('net_pnl_usdt'), fnum(v4.get('net_pnl_usdt')))
    v4_net_pnl_negative = v4_net_pnl < 0
    if v4_net_pnl_negative:
        execution_context.append('v4_net_pnl_negative')

    hard = advice.get('hard_blocks') or []
    long_blocks = sum(1 for r in hard if str(r.get('side')) == 'long')
    short_blocks = sum(1 for r in hard if str(r.get('side')) == 'short')
    if long_blocks > short_blocks:
        execution_context.append('v4_research_blocks_long_more_than_short')
    elif short_blocks > long_blocks:
        execution_context.append('v4_research_blocks_short_more_than_long')

    if weighted_change <= -1.0 and top_avg <= -0.75 and score > 0.4:
        score = 0.4
        reasons.append('positive_count_capped_by_volume_weakness')

    short_term_long_conflict = coverage_pct >= 80 and (
        short_1h_pos <= 30 or short_2h_pos <= 30 or short_1h_avg <= -0.5 or short_2h_avg <= -0.75
    )
    if short_term_long_conflict and score > 0.79:
        score = 0.79
        reasons.append('long_bias_capped_by_short_term_reversal')

    if score <= -0.8:
        bias = 'short'
        confidence = min(0.9, 0.55 + abs(score) / 5)
        long_mult = 0.35
        short_mult = 1.0
    elif score >= 0.8:
        bias = 'long'
        confidence = min(0.9, 0.55 + abs(score) / 5)
        long_mult = 1.0
        short_mult = 0.35
    else:
        bias = 'neutral'
        confidence = max(0.35, min(0.6, 0.45 + abs(score) / 5))
        long_mult = 0.75
        short_mult = 0.75

    # Extreme sentiment caps same-direction chase size; it does not reject the trade.
    if fear_greed_usable and bias == 'short' and fear_greed_value <= 25:
        short_mult = min(short_mult, 0.55 if extreme_fear_recovery else 0.85)
        reasons.append('extreme_fear_short_risk_capped')
    elif fear_greed_usable and bias == 'long' and fear_greed_value >= 75:
        long_mult = min(long_mult, 0.55 if extreme_greed_reversal else 0.85)
        reasons.append('extreme_greed_long_risk_capped')

    long_stress_reasons: list[str] = []
    if neg_pct >= 58:
        long_stress_reasons.append('global_negative_breadth')
    if top_neg_pct >= 55:
        long_stress_reasons.append('top_volume_negative_breadth')
    if v4_neg_pct >= 52:
        long_stress_reasons.append('v4_universe_negative_tilt')
    if breadth_state == 'mixed_breadth':
        long_stress_reasons.append('research_breadth_mixed')
    if weak_vs_btc_pct >= 45:
        long_stress_reasons.append('alts_weak_vs_btc')
    if v4_net_pnl_negative:
        long_stress_reasons.append('v4_realized_performance_negative')
    if long_blocks > short_blocks:
        long_stress_reasons.append('v4_research_blocks_long_more')

    if bias == 'long' and long_stress_reasons:
        stress_count = len(long_stress_reasons)
        if stress_count >= 4:
            long_mult = min(long_mult, 0.5)
            short_mult = max(short_mult, 0.5)
            bias = 'cautious_long'
            confidence = min(confidence, 0.6)
            reasons.append('long_risk_capped_by_breadth_and_v4_stress')
        elif stress_count >= 2:
            long_mult = min(long_mult, 0.75)
            short_mult = max(short_mult, 0.35)
            bias = 'weak_long'
            confidence = min(confidence, 0.65)
            reasons.append('long_risk_reduced_by_partial_stress')

    if abs(score) < 0.4:
        reasons.append('mixed_or_low_confidence_market')
    if coverage_pct < 80 or breadth_state == 'mixed_breadth' or 'insufficient' in forecast:
        confidence = min(confidence, 0.6)
        reasons.append('confidence_capped_by_evidence_quality')

    return {
        'market_bias': bias,
        'confidence': round(confidence, 3),
        'score': round(score, 4),
        'risk_multipliers': {
            'long': long_mult,
            'short': short_mult,
        },
        'notes': reasons,
        'execution_context_notes': execution_context,
        'risk_stress_notes': {
            'long': long_stress_reasons,
        },
        'fear_and_greed_context': {
            'value': fear_and_greed.get('value'),
            'classification': fear_and_greed.get('classification'),
            'usable': fear_greed_usable,
            'extreme_fear_recovery': extreme_fear_recovery,
            'extreme_greed_reversal': extreme_greed_reversal,
        },
        'quality': {
            'status': 'usable' if coverage_pct >= 80 else 'insufficient_short_term_coverage',
            'short_term_coverage_pct': coverage_pct,
            'short_term_long_conflict': short_term_long_conflict,
        },
    }


def main() -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    DASHBOARD_REPORTS.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    started = time.time()
    fetch_error = None
    tickers = []
    ticker_source = 'live'
    ticker_cache_meta = None
    fng_data = {'value': None, 'classification': None, 'fetch_error': None}
    try:
        data = fetch_json(BINANCE_24H)
        tickers = data if isinstance(data, list) else []
        if tickers:
            write_ticker_cache(tickers)
    except Exception as exc:
        fetch_error = str(exc)
        cached_rows, ticker_cache_meta = read_ticker_cache()
        if cached_rows:
            tickers = cached_rows
            ticker_source = 'cache_fallback'
            fetch_error = f'{fetch_error} | using_cached_24h_snapshot'

    try:
        fng_resp = fetch_json(FNG_API_URL, timeout=5, retries=2)
        if isinstance(fng_resp, dict) and isinstance(fng_resp.get('data'), list) and fng_resp['data']:
            item = fng_resp['data'][0]
            fng_data['value'] = fnum(item.get('value'), None)
            fng_data['classification'] = item.get('value_classification')
    except Exception as exc:
        fng_data['fetch_error'] = str(exc)

    v4_symbols = active_symbols_from_v4()
    global_mkt = summarize_tickers(tickers)
    v4_mkt = summarize_tickers(tickers, v4_symbols) if tickers else {'symbols': 0}
    short_term = summarize_short_term(v4_symbols | MAJOR_SYMBOLS)
    breadth = read_json(REPORTS / 'market_breadth_summary.json', {})
    regime = read_json(REPORTS / 'meta_regime_forecast.json', {})
    v4 = read_json(REPORTS / 'v4_research_room_summary.json', {})
    advice = read_json(REPORTS / 'execution_policy_advice.json', {})
    decision = classify(global_mkt, v4_mkt, short_term, breadth, regime, v4, advice, fng_data)

    updated_at = now_iso()
    report = {
        'schema_version': 'market_sentiment_advice_v2',
        'source_layer': 'research_lab',
        'producer': 'research_lab/scripts/build_market_sentiment_advice.py',
        'generated_at': updated_at,
        'valid_until': (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat(),
        'advice_version': 'market_sentiment_advice_v2_live_multihorizon',
        'updated_at': updated_at,
        'version': 'market_sentiment_advice_v2_live_multihorizon',
        'mode': 'live_risk_advice',
        'writes_to_live_system': False,
        'eligible_for_v4_risk_router': True,
        'operator_note': 'Live public market advice consumed only through V4 fail-safe validation.',
        'market_data_source': {
            'environment': (
                'binance_futures_demo'
                if 'demo-fapi.binance.com' in BINANCE_PUBLIC_BASE_URL
                else 'binance_futures_live'
            ),
            'base_url': BINANCE_PUBLIC_BASE_URL,
            'ticker_24h_url': BINANCE_24H,
            'ticker_source': ticker_source,
            'ticker_cache': ticker_cache_meta,
        },
        'source_latency_seconds': round(time.time() - started, 3),
        'fetch_error': fetch_error,
        'decision': decision,
        'binance_futures_24h': global_mkt,
        'v4_symbol_universe_24h': v4_mkt,
        'v4_and_major_short_term': short_term,
        'v4_symbol_count': len(v4_symbols),
        'research_breadth': {
            'last_dt': breadth.get('last_dt'),
            'breadth_state': breadth.get('breadth_state'),
            'bear_pressure_pct': breadth.get('bear_pressure_pct'),
            'weak_vs_btc_pct': breadth.get('weak_vs_btc_pct'),
            'rs_neg2_pct': breadth.get('rs_neg2_pct'),
            'rs_pos2_pct': breadth.get('rs_pos2_pct'),
            'risk_flags': breadth.get('risk_flags') or [],
        },
        'meta_regime': {
            'current_regime': regime.get('current_regime'),
            'forecast_regime': regime.get('forecast_regime'),
            'forecast_probability': regime.get('forecast_probability'),
            'primary_risk': regime.get('primary_risk'),
        },
        'fear_and_greed': fng_data,
        'v4_context': {
            'net_pnl_usdt': (v4.get('headline') or {}).get('net_pnl_usdt'),
            'winrate_pct': (v4.get('headline') or {}).get('winrate_pct'),
            'hard_blocks': len(advice.get('hard_blocks') or []),
            'risk_reductions': len(advice.get('risk_reductions') or []),
            'allow_normal': len(advice.get('allow_normal') or []),
        },
    }

    atomic_write_json(OUT, report)
    atomic_write_json(DASHBOARD_OUT, report)
    print(json.dumps({'status': 'ok', 'out': str(OUT), 'bias': decision['market_bias'], 'confidence': decision['confidence'], 'fetch_error': fetch_error}))


if __name__ == '__main__':
    main()
