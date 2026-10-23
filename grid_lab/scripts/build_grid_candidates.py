#!/usr/bin/env python3
"""Grid Lab V0a - Grid aday secici (salt-okunur eligibility engine).

Plan: /srv/ai-server/trading/GRID_REGIME_FILTERED_BOT_PLAN.md
Hicbir emir acmaz, hicbir canli dosyayi degistirmez; yalniz mevcut
rapor/runtime verilerini TUKETIR ve grid_candidates.json uretir.

Uretici: Claude (Fable 5) - operator onayi ile, 2026-07-09
"""
from __future__ import annotations

import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path("/srv/ai-server/trading")
LAB = ROOT / "grid_lab"
CONFIG_PATH = LAB / "config" / "grid_lab.json"
OUT_PATH = LAB / "runtime" / "grid_candidates.json"

COLLECTOR = "http://127.0.0.1:8000"
FORECAST_SIGNALS = ROOT / "signal_layer" / "runtime" / "forecast_signals.json"
LATEST_SIGNALS = ROOT / "signal_layer" / "runtime" / "latest_signals.json"
TRADEABLE_PLANS = ROOT / "signal_layer" / "runtime" / "tradeable_plans.json"
POSITIONS_STATE = ROOT / "execution_layer_v4" / "runtime" / "positions_state.json"
LLM_MIRROR_QUEUE = ROOT / "execution_layer_v4" / "runtime" / "llm_v4_mirror_queue.json"
SENTIMENT = ROOT / "research_lab" / "reports" / "market_sentiment_advice.json"
BREADTH = ROOT / "research_lab" / "reports" / "market_breadth_summary.json"
REGIME = ROOT / "research_lab" / "reports" / "meta_regime_forecast.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "schema_version": "grid_lab_config_v1",
    "atr_period": 14,
    "atr_pct_min": 0.8,
    "atr_pct_max": 5.0,
    "donchian_bars_1h": 48,
    "range_width_pct_min": 2.0,
    "range_position_band": [0.20, 0.80],
    "breakout_proximity_pct": 1.0,
    "trend_4h_bars": 6,
    "trend_4h_max_abs_change_pct": 10.0,
    "signal_density_bias_threshold": 2,
    "funding_flag_abs": 0.0005,
    "funding_block_abs": 0.0010,
    "spacing_atr_mult": 0.35,
    "spacing_pct_min": 0.30,
    "grid_count_min": 4,
    "grid_count_max": 12,
    "max_symbols_evaluated": 120,
    "forecast_stale_seconds": 7200,
    "grid_notional_usdt": 200.0,
    "per_level_min_usdt": 15.0,
    "geometric_min_width_pct": 6.0,
    "stop_atr_buffer_mult": 0.5,
    "leverage_atr_bands": [[1.5, 3], [3.0, 2], [99.0, 1]],
    "expected_days_min": 1.0,
    "expected_days_max": 14.0,
    "range_traverse_factor": 2.0,
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def http_json(url: str, timeout: int = 10) -> Any:
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fnum(v: Any, d: float | None = None) -> float | None:
    try:
        x = float(v)
        if x != x:
            return d
        return x
    except Exception:
        return d


def collector_bars(symbol: str, timeframe: str, limit: int) -> list[dict[str, Any]]:
    try:
        data = http_json(f"{COLLECTOR}/ws-collector/bars?symbol={symbol}&timeframe={timeframe}&limit={limit}")
        return [b for b in (data.get("bars") or []) if b.get("closed")]
    except Exception:
        return []


def atr_pct(bars: list[dict[str, Any]], period: int) -> float | None:
    if len(bars) < period + 1:
        return None
    trs: list[float] = []
    prev_close = fnum(bars[0].get("close"))
    for b in bars[1:]:
        h, l, c = fnum(b.get("high")), fnum(b.get("low")), fnum(b.get("close"))
        if None in (h, l, c) or prev_close is None:
            return None
        trs.append(max(h - l, abs(h - prev_close), abs(l - prev_close)))
        prev_close = c
    if len(trs) < period or not prev_close:
        return None
    atr = sum(trs[-period:]) / period
    return atr / prev_close * 100.0


def blocked_symbols() -> set[str]:
    out: set[str] = set()
    state = read_json(POSITIONS_STATE, {})
    for row in state.get("positions") or []:
        if isinstance(row, dict) and row.get("position_open"):
            out.add(str(row.get("symbol") or "").upper())
    plans = read_json(TRADEABLE_PLANS, {})
    plan_rows = plans.get("plans") if isinstance(plans, dict) else plans
    for row in plan_rows or []:
        if isinstance(row, dict) and row.get("tradeable"):
            out.add(str(row.get("symbol") or "").upper())
    queue = read_json(LLM_MIRROR_QUEUE, {})
    for row in queue.get("tradeable_plans") or queue.get("plans") or []:
        if isinstance(row, dict):
            out.add(str(row.get("symbol") or "").upper())
    out.discard("")
    return out


def chronos_state(symbol: str, forecasts: dict[str, Any]) -> tuple[str, str]:
    """(state, direction) — sembolun herhangi bir TF'inde en guclu konsensus."""
    best = ("unknown", "none")
    rank = {"strong_agreement": 3, "agreement": 2, "partial": 1}
    for key, row in forecasts.items():
        if not isinstance(row, dict) or not key.startswith(symbol + "|"):
            continue
        cons = row.get("consensus") if isinstance(row.get("consensus"), dict) else {}
        state = str(cons.get("state") or "unknown")
        if rank.get(state, 0) > rank.get(best[0], 0):
            best = (state, str(cons.get("direction") or "none"))
    return best


def signal_density(latest: dict[str, Any]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    rows = latest.get("signals") if isinstance(latest, dict) else None
    if rows is None and isinstance(latest, dict):
        rows = []
        for v in latest.values():
            if isinstance(v, list):
                rows.extend(x for x in v if isinstance(x, dict))
    for s in rows or []:
        if not isinstance(s, dict):
            continue
        sym = str(s.get("symbol") or "").upper()
        side = str(s.get("side") or "").lower()
        if not sym or side not in ("long", "short"):
            continue
        out.setdefault(sym, {"long": 0, "short": 0})[side] += 1
    return out


def fetch_funding() -> dict[str, float]:
    try:
        rows = http_json("https://fapi.binance.com/fapi/v1/premiumIndex", timeout=15)
        out = {}
        for r in rows:
            v = fnum(r.get("lastFundingRate"))
            if v is not None:
                out[str(r.get("symbol") or "").upper()] = v
        return out
    except Exception:
        return {}


def grid_advice(
    cfg: dict[str, Any],
    mode: str,
    last_close: float,
    range_low: float,
    range_high: float,
    width_pct: float,
    a_pct: float,
    count: int,
    spacing_pct: float,
) -> dict[str, Any]:
    """Uygun sembol icin tam grid tavsiye plani. TAVSIYE SINYALIDIR, emir degildir."""
    geometric = width_pct >= float(cfg["geometric_min_width_pct"])
    step_type = "geometric" if geometric else "arithmetic"

    # Grid seviyeleri
    levels: list[float] = []
    if count >= 2:
        if geometric:
            ratio = (range_high / range_low) ** (1.0 / count)
            levels = [range_low * (ratio ** i) for i in range(count + 1)]
        else:
            step = (range_high - range_low) / count
            levels = [range_low + step * i for i in range(count + 1)]

    # Stop seviyeleri (grid stopsuz CALISMAZ - plan kurali)
    buf = float(cfg["stop_atr_buffer_mult"]) * a_pct / 100.0
    stop_lower = range_low * (1.0 - buf)
    stop_upper = range_high * (1.0 + buf)

    # Kaldirac onerisi: volatilite arttikca duser
    leverage = 1
    for band_max, lev in cfg["leverage_atr_bands"]:
        if a_pct <= float(band_max):
            leverage = int(lev)
            break

    # Trail mantigi: neutral gridde iki tarafli stop, trail yok;
    # biased gridde lehte yonde pencere kaydirma (trail), aleyhte yonde stop.
    trail_up = mode == "long_biased"
    trail_down = mode == "short_biased"
    trail_up_trigger = round(range_high * 0.995, 10) if trail_up else None
    trail_down_trigger = round(range_low * 1.005, 10) if trail_down else None

    # Kotu senaryo envanter kaybi: fiyat mevcut noktadan alt stopa yururse
    # altta kalan tum buy seviyeleri dolar (neutral varsayimi).
    notional = float(cfg["grid_notional_usdt"])
    per_level = notional / count if count else 0.0
    buy_levels = [lv for lv in levels if lv < last_close]
    sell_levels = [lv for lv in levels if lv > last_close]
    loss_down = sum(per_level * (lv - stop_lower) / lv for lv in buy_levels)
    loss_up = sum(per_level * (stop_upper - lv) / lv for lv in sell_levels)
    # Notional zaten kaldiracli pozisyon buyuklugu; kaldiracla tekrar carpmak cifte sayimdi (2026-07-09 duzeltme).
    est_max_loss = round(max(loss_down, loss_up), 2)

    # Beklenen acik kalma suresi (kaba tahmin): 1h ATR -> gunluk ~ATR*4.9;
    # fiyatin rangei ~traverse_factor kez katetmesi varsayimi.
    daily_atr_pct = a_pct * 4.9
    est_days = (width_pct / daily_atr_pct) * float(cfg["range_traverse_factor"]) if daily_atr_pct > 0 else None
    if est_days is not None:
        est_days = round(min(float(cfg["expected_days_max"]), max(float(cfg["expected_days_min"]), est_days)), 1)

    # Gercek adim: seviyeler banda esit dagitilir; kelepce devredeyse ATR-adimi degil bant/count gecerlidir.
    per_step_gross_pct = round(width_pct / count, 4) if count else round(spacing_pct, 4)
    fee_rt_pct = 0.04  # maker-only varsayimi (%0.02 x2); plan geregi taker grid yok
    return {
        "advice_version": "grid_advice_v1",
        "step_type": step_type,
        "grid_count": count,
        "grid_lower": range_low,
        "grid_upper": range_high,
        "grid_levels": [round(lv, 10) for lv in levels],
        "spacing_pct": per_step_gross_pct,
        "per_step_net_pct_maker": round(per_step_gross_pct - fee_rt_pct, 4),
        "suggested_notional_usdt": notional,
        "per_level_notional_usdt": round(per_level, 2),
        "suggested_leverage": leverage,
        "required_margin_usdt": round(notional / leverage, 2) if leverage else None,
        "stop_enabled": True,
        "stop_lower": round(stop_lower, 10),
        "stop_upper": round(stop_upper, 10) if mode != "short_biased" or True else None,
        "trail_up": trail_up,
        "trail_up_trigger": trail_up_trigger,
        "trail_down": trail_down,
        "trail_down_trigger": trail_down_trigger,
        "est_max_loss_usdt": est_max_loss,
        "est_open_days": est_days,
        "execution_note": "maker_only_limit; tavsiye sinyalidir, otomatik emir yok",
    }


def evaluate_symbol(
    symbol: str,
    cfg: dict[str, Any],
    blocked: set[str],
    forecasts: dict[str, Any],
    density: dict[str, dict[str, int]],
    funding: dict[str, float],
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "symbol": symbol,
        "grid_eligible": False,
        "grid_mode": "blocked",
        "reason": None,
        "range_low": None,
        "range_high": None,
        "atr_pct": None,
        "suggested_grid_count": None,
        "suggested_spacing_pct": None,
        "risk_score": None,
        "notes": [],
    }

    if symbol in blocked:
        row["reason"] = "trend_engine_active_position_or_plan"
        return row

    c_state, c_dir = chronos_state(symbol, forecasts)
    if c_state == "strong_agreement":
        row["reason"] = f"chronos_strong_direction_{c_dir}"
        return row
    if c_state != "unknown":
        row["notes"].append(f"chronos_{c_state}_{c_dir}")

    bars_1h = collector_bars(symbol, "1h", max(int(cfg["donchian_bars_1h"]) + 2, int(cfg["atr_period"]) + 2))
    if len(bars_1h) < int(cfg["atr_period"]) + 2:
        row["reason"] = "insufficient_1h_bars"
        return row
    bars_4h = collector_bars(symbol, "4h", int(cfg["trend_4h_bars"]) + 1)

    last_close = fnum(bars_1h[-1].get("close"))
    if not last_close:
        row["reason"] = "missing_last_close"
        return row

    a_pct = atr_pct(bars_1h, int(cfg["atr_period"]))
    row["atr_pct"] = round(a_pct, 4) if a_pct is not None else None
    if a_pct is None:
        row["reason"] = "atr_unavailable"
        return row
    if a_pct < float(cfg["atr_pct_min"]):
        row["reason"] = f"atr_too_low_{a_pct:.2f}pct"
        return row
    if a_pct > float(cfg["atr_pct_max"]):
        row["reason"] = f"atr_explosive_{a_pct:.2f}pct"
        return row

    window = bars_1h[-int(cfg["donchian_bars_1h"]):]
    highs = [fnum(b.get("high")) for b in window]
    lows = [fnum(b.get("low")) for b in window]
    if any(v is None for v in highs) or any(v is None for v in lows):
        row["reason"] = "bad_bar_data"
        return row
    range_high, range_low = max(highs), min(lows)
    row["range_high"], row["range_low"] = range_high, range_low
    width_pct = (range_high - range_low) / last_close * 100.0
    if width_pct < float(cfg["range_width_pct_min"]):
        row["reason"] = f"range_too_narrow_{width_pct:.2f}pct"
        return row

    pos = (last_close - range_low) / (range_high - range_low) if range_high > range_low else 0.5
    lo_band, hi_band = cfg["range_position_band"]
    prox = float(cfg["breakout_proximity_pct"]) / 100.0
    if last_close >= range_high * (1 - prox) or last_close <= range_low * (1 + prox) or not (lo_band <= pos <= hi_band):
        row["reason"] = f"near_range_edge_pos_{pos:.2f}"
        return row

    if len(bars_4h) >= 2:
        c0 = fnum(bars_4h[0].get("close"))
        if c0:
            chg = abs(last_close / c0 - 1) * 100.0
            if chg >= float(cfg["trend_4h_max_abs_change_pct"]):
                row["reason"] = f"strong_4h_trend_{chg:.1f}pct"
                return row

    dens = density.get(symbol, {"long": 0, "short": 0})
    diff = dens["long"] - dens["short"]
    thr = int(cfg["signal_density_bias_threshold"])
    mode = "neutral"
    if diff >= thr:
        mode = "long_biased"
    elif diff <= -thr:
        mode = "short_biased"
    row["notes"].append(f"signal_density_L{dens['long']}_S{dens['short']}")

    fr = funding.get(symbol)
    if fr is not None:
        if abs(fr) >= float(cfg["funding_block_abs"]):
            row["reason"] = f"funding_extreme_{fr:.4%}"
            return row
        if abs(fr) >= float(cfg["funding_flag_abs"]):
            row["notes"].append(f"funding_elevated_{fr:.4%}")

    spacing = max(float(cfg["spacing_atr_mult"]) * a_pct, float(cfg["spacing_pct_min"]))
    count = int(width_pct / spacing) if spacing > 0 else 0
    # Butce tavani: seviye basi notional exchange minimumunun altina dusmesin
    budget_cap = int(float(cfg.get("grid_notional_usdt", 200.0)) / float(cfg.get("per_level_min_usdt", 15.0)))
    count = max(int(cfg["grid_count_min"]), min(int(cfg["grid_count_max"]), budget_cap, count))

    centrality = 1.0 - abs(pos - 0.5) * 2.0
    atr_band = 1.0 - abs(a_pct - (float(cfg["atr_pct_min"]) + float(cfg["atr_pct_max"])) / 2) / float(cfg["atr_pct_max"])
    funding_ok = 1.0 if fr is None or abs(fr) < float(cfg["funding_flag_abs"]) else 0.6
    balance = 1.0 if mode == "neutral" else 0.8
    risk_score = round(max(0.0, min(1.0, 0.40 * centrality + 0.30 * atr_band + 0.15 * funding_ok + 0.15 * balance)), 3)

    row.update({
        "grid_eligible": True,
        "grid_mode": mode,
        "reason": "range_regime_ok",
        "suggested_grid_count": count,
        "suggested_spacing_pct": round(spacing, 4),
        "risk_score": risk_score,
        "range_position": round(pos, 4),
        "range_width_pct": round(width_pct, 4),
        "last_price": last_close,
        "advice": grid_advice(cfg, mode, last_close, range_low, range_high, width_pct, a_pct, count, max(float(cfg["spacing_atr_mult"]) * a_pct, float(cfg["spacing_pct_min"]))),
    })
    return row


def main() -> int:
    started = time.time()
    cfg = {**DEFAULT_CONFIG, **read_json(CONFIG_PATH, {})}
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    try:
        symbols = [str(s).upper() for s in (http_json(f"{COLLECTOR}/ws-collector/symbols").get("symbols") or [])]
    except Exception as exc:
        payload = {"schema_version": "grid_candidates_v1", "generated_at": now_iso(), "ok": False,
                   "error": f"collector_unreachable:{exc}", "candidates": []}
        OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    symbols = symbols[: int(cfg["max_symbols_evaluated"])]

    forecasts_doc = read_json(FORECAST_SIGNALS, {})
    forecasts = forecasts_doc.get("forecasts") if isinstance(forecasts_doc.get("forecasts"), dict) else {}
    forecast_age = None
    try:
        forecast_age = (datetime.now(timezone.utc) - datetime.fromisoformat(str(forecasts_doc.get("updated_at")).replace("Z", "+00:00"))).total_seconds()
        if forecast_age > float(cfg["forecast_stale_seconds"]):
            forecasts = {}
    except Exception:
        forecasts = {}

    blocked = blocked_symbols()
    density = signal_density(read_json(LATEST_SIGNALS, {}))
    funding = fetch_funding()
    sentiment = read_json(SENTIMENT, {})
    regime = read_json(REGIME, {})
    breadth = read_json(BREADTH, {})

    candidates = [evaluate_symbol(s, cfg, blocked, forecasts, density, funding) for s in symbols]
    eligible = [c for c in candidates if c["grid_eligible"]]
    eligible.sort(key=lambda c: -(c.get("risk_score") or 0))

    payload = {
        "schema_version": "grid_candidates_v1",
        "producer": "grid_lab/scripts/build_grid_candidates.py",
        "signed_by": "Claude (Fable 5) - operator onayi ile",
        "generated_at": now_iso(),
        "ok": True,
        "mode": "eligibility_only_no_orders",
        "elapsed_seconds": round(time.time() - started, 2),
        "universe_count": len(symbols),
        "eligible_count": len(eligible),
        "blocked_by_trend_engine": sorted(blocked & set(symbols)),
        "global_context": {
            "market_bias": (sentiment.get("decision") or {}).get("market_bias"),
            "sentiment_confidence": (sentiment.get("decision") or {}).get("confidence"),
            "breadth_state": breadth.get("breadth_state"),
            "regime_forecast": regime.get("forecast_regime") or regime.get("current_regime"),
            "chronos_forecast_age_seconds": round(forecast_age, 1) if forecast_age is not None else None,
            "funding_symbols": len(funding),
        },
        "reason_summary": {},
        "candidates": candidates,
    }
    from collections import Counter
    payload["reason_summary"] = dict(Counter(str(c.get("reason")) for c in candidates).most_common())

    tmp = OUT_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(OUT_PATH)
    print(json.dumps({
        "status": "ok", "universe": len(symbols), "eligible": len(eligible),
        "top": [(c["symbol"], c["grid_mode"], c["risk_score"]) for c in eligible[:6]],
        "elapsed_sec": payload["elapsed_seconds"],
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
