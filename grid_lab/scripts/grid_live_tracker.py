#!/usr/bin/env python3
"""Grid canli takip motoru (V1 - gercek zamanli fiyat, 2026-07-13).

Onceki mum-replay (V0a/V0b) yaklasimi 15dk mumun sadece low/high'ini gordugu
icin mum ici sirayi bilemiyordu: fiyat iki grid arasinda 15dk'da 6 kez gidip
gelse bile tek gecis sayiyor, round-trip basarimini yaniltiyordu. Bu motor
ana collector'a DOKUNMADAN, bagimsiz olarak Binance public REST'ten
(fapi.binance.com/fapi/v1/ticker/price - funding ile ayni kaynak) her ~15sn'de
TUM sembollerin fiyatini TEK batch cagriyla ceker ve her takibin seviye durum
makinesini GERCEK gozlenen ardisik fiyatlarla gunceller. Emir acmaz, salt
kagit simulasyonu. Uretici: Claude (Fable 5) - operator onayi ile, 2026-07-13
"""
from __future__ import annotations

import json
import signal
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

LAB = Path("/srv/ai-server/trading/grid_lab")
CANDIDATES = LAB / "runtime" / "grid_candidates.json"
TRACKING = LAB / "runtime" / "grid_advice_tracking.json"
PERFORMANCE = LAB / "runtime" / "grid_advice_performance.json"
PRICE_URL = "https://fapi.binance.com/fapi/v1/ticker/price"  # 2026-07-13: grid saf kagit, emir acmaz -> gercek piyasa (canli) fiyatiyla takip; bantlar demo collector 48h gecmis mumdan ~ayni

FEE_RT_PCT = 0.04          # round-trip maker komisyon (%)
MAX_TRACK_DAYS = 7.0
TOP_N = 5
POLL_SECONDS = 5           # 2026-07-13: 15->5, fill/RT fidelitesi (limit-emir grid ine yakinsama; canli veride ucuz)
CLOSED_KEEP = 500
RECENT_CLOSED_N = 20
ENGINE_VERSION = "grid_tracker_live_v1_20260713"
SIGNED_BY = "Claude (Fable 5) - operator onayi ile"
DATA_SOURCE = "demo_rest_ticker" if "demo-fapi" in PRICE_URL else "live_rest_ticker"  # kaynagi URL den turet

_RUN = True


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def parse_iso(ts: str) -> datetime:
    dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json_atomic(path: Path, obj: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=True, indent=2), encoding="utf-8")
    tmp.replace(path)


# --------------------------------------------------------------- fiyat kaynagi

def fetch_all_prices() -> dict[str, float]:
    """Tek batch cagri: tum sembollerin son islem fiyati. Public market data."""
    req = urllib.request.Request(PRICE_URL, headers={"User-Agent": "grid-lab/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        rows = json.loads(resp.read().decode("utf-8"))
    out: dict[str, float] = {}
    for row in rows if isinstance(rows, list) else []:
        try:
            out[str(row["symbol"]).upper()] = float(row["price"])
        except (KeyError, TypeError, ValueError):
            continue
    return out


# ------------------------------------------------------------ kayit yardimci

def init_level_states(levels: list[float]) -> dict[str, dict[str, Any]]:
    ordered = sorted(float(p) for p in levels)
    return {str(i): {"price": p, "state": "empty"} for i, p in enumerate(ordered)}


def reset_counters(rec: dict[str, Any]) -> None:
    rec["level_crossings"] = 0
    rec["touches"] = 0          # UI uyumlulugu: artik gercek yonlu gecis sayisi
    rec["sim_round_trips"] = 0
    rec["sim_level_fills"] = 0
    rec["sim_grid_pnl_usdt"] = 0.0
    rec["sim_inventory_loss_usdt"] = 0.0
    rec["sim_net_usdt"] = 0.0
    rec["min_price"] = None
    rec["max_price"] = None


def inventory_loss_usdt(states: dict[str, dict[str, Any]], entry: float,
                        per_level: float, stop_lower: float, stop_upper: float) -> float:
    loss = 0.0
    for st in states.values():
        if st.get("state") != "filled":
            continue
        level = float(st["price"])
        if level <= 0:
            continue
        if level < entry:
            loss += per_level * (level - stop_lower) / level
        elif level > entry:
            loss += per_level * (stop_upper - level) / level
    return loss


def open_inventory_stats(states: dict[str, dict[str, Any]], entry: float,
                         per_level: float, stop_lower: float,
                         stop_upper: float) -> tuple[int, float, float]:
    count = sum(1 for st in states.values() if st.get("state") == "filled")
    notional = round(count * per_level, 6)
    risk = round(inventory_loss_usdt(states, entry, per_level, stop_lower, stop_upper), 6)
    return count, notional, risk


# --------------------------------------------------------------- simulasyon

def observe_price(rec: dict[str, Any], price: float, now_iso: str) -> None:
    """Tek gercek fiyat gozlemi ile seviye durum makinesini gunceller.

    Onceki gozlemden (last_price) bu fiyata kadarki hareket araligi [lo,hi]
    hangi seviyeleri gectiyse fill/round-trip/stop mantigi uygulanir. Ana
    fark mum-replay'den: bu GERCEK ardisik fiyat, mum low/high tahmini degil;
    15sn cozunurluk 15dk mumdan ~60x daha ince, mum ici sira belirsizligi yok.
    """
    p0 = rec.get("last_price")
    if p0 is None:
        p0 = price
    lo, hi = (price, p0) if price < p0 else (p0, price)

    states = rec["level_states"]
    order = sorted(states.keys(), key=int)
    prices = [float(states[k]["price"]) for k in order]
    entry = float(rec["entry_price"])
    per_level = float(rec["per_level_notional"])
    stop_lower = float(rec["stop_lower"])
    stop_upper = float(rec["stop_upper"])

    rec["min_price"] = price if rec.get("min_price") is None else min(float(rec["min_price"]), price)
    rec["max_price"] = price if rec.get("max_price") is None else max(float(rec["max_price"]), price)

    # gercek yonlu gecis: p0 ve price seviyenin ZIT taraflarinda ise (loitering sayilmaz)
    for L in prices:
        if (p0 - L) * (price - L) < 0:
            rec["level_crossings"] = int(rec.get("level_crossings") or 0) + 1
    rec["touches"] = rec["level_crossings"]

    # seviye gecisleri (seviye basina en fazla bir gecis; elif garanti eder)
    for i, key in enumerate(order):
        st = states[key]
        level = prices[i]
        if level < entry:
            # alim merdiveni: bos->fill (lo<=L); dolu->ust komsudan satis (hi>=L_up)
            if st["state"] == "empty":
                if lo <= level:
                    st["state"] = "filled"
                    rec["sim_level_fills"] = int(rec["sim_level_fills"]) + 1
            elif i + 1 < len(prices) and hi >= prices[i + 1]:
                gross_pct = (prices[i + 1] - level) / level * 100.0
                rec["sim_grid_pnl_usdt"] = float(rec["sim_grid_pnl_usdt"]) + \
                    per_level * (gross_pct - FEE_RT_PCT) / 100.0
                rec["sim_round_trips"] = int(rec["sim_round_trips"]) + 1
                st["state"] = "empty"
        elif level > entry:
            # satis merdiveni: bos->fill (hi>=L); dolu->alt komsudan geri alim (lo<=L_dn)
            if st["state"] == "empty":
                if hi >= level:
                    st["state"] = "filled"
                    rec["sim_level_fills"] = int(rec["sim_level_fills"]) + 1
            elif i - 1 >= 0 and lo <= prices[i - 1]:
                gross_pct = (level - prices[i - 1]) / level * 100.0
                rec["sim_grid_pnl_usdt"] = float(rec["sim_grid_pnl_usdt"]) + \
                    per_level * (gross_pct - FEE_RT_PCT) / 100.0
                rec["sim_round_trips"] = int(rec["sim_round_trips"]) + 1
                st["state"] = "empty"
        # level == entry: fill hedefi degil, komsu cikis fiyati

    # stop kontrolu (aralik bazli - iki gozlem arasinda kirildiysa da yakalanir)
    if lo <= stop_lower or hi >= stop_upper:
        reason = "stop_lower_break" if lo <= stop_lower else "stop_upper_break"
        loss = inventory_loss_usdt(states, entry, per_level, stop_lower, stop_upper)
        rec["sim_inventory_loss_usdt"] = round(float(rec["sim_inventory_loss_usdt"]) + loss, 6)
        rec["status"] = "closed"
        rec["close_reason"] = reason
        rec["closed_at"] = now_iso

    rec["sim_grid_pnl_usdt"] = round(float(rec["sim_grid_pnl_usdt"]), 6)
    rec["last_price"] = price


def unrealized_pnl_usdt(states: dict[str, dict[str, Any]], entry: float,
                        per_level: float, current_price: float) -> float:
    """Acik (filled) seviyelerin SU ANKI fiyatta gerceklesMEMIS PnL'i (Binance
    'Unrealized PnL' esdegeri). Neutral grid: entry alti LONG, entry ustu SHORT.
    Toplam = grid kari (gerceklesmis turlar) + bu deger."""
    if current_price <= 0:
        return 0.0
    pnl = 0.0
    for st in states.values():
        if st.get("state") != "filled":
            continue
        level = float(st["price"])
        if level <= 0:
            continue
        if level < entry:
            pnl += per_level * (current_price - level) / level
        elif level > entry:
            pnl += per_level * (level - current_price) / level
    return pnl


def evaluate_record(rec: dict[str, Any], prices: dict[str, float], now: datetime, now_iso: str) -> None:
    price = prices.get(str(rec.get("symbol") or "").upper())
    if price is not None and price > 0:
        observe_price(rec, price, now_iso)
    rec["last_eval_at"] = now_iso
    rec["age_days"] = round((now - parse_iso(rec["started_at"])).total_seconds() / 86400.0, 4)
    rec["sim_net_usdt"] = round(float(rec["sim_grid_pnl_usdt"]) - float(rec["sim_inventory_loss_usdt"]), 6)
    rec["data_source"] = DATA_SOURCE
    rec["engine_version"] = ENGINE_VERSION
    if rec.get("status") == "active":
        cnt, notional, risk = open_inventory_stats(
            rec["level_states"], float(rec["entry_price"]), float(rec["per_level_notional"]),
            float(rec["stop_lower"]), float(rec["stop_upper"]))
        rec["open_fill_count"] = cnt
        rec["open_inventory_usdt"] = notional
        rec["open_inventory_risk_usdt"] = risk
        unreal = unrealized_pnl_usdt(rec["level_states"], float(rec["entry_price"]),
                                     float(rec["per_level_notional"]), float(rec["last_price"]))
        rec["sim_unrealized_pnl_usdt"] = round(unreal, 6)
        rec["sim_total_pnl_usdt"] = round(float(rec["sim_grid_pnl_usdt"]) + unreal, 6)
        entry_p = float(rec["entry_price"])
        rec["grid_count"] = len(rec["level_states"])
        rec["open_long_count"] = sum(1 for st in rec["level_states"].values()
                                      if st.get("state") == "filled" and float(st["price"]) < entry_p)
        rec["open_short_count"] = sum(1 for st in rec["level_states"].values()
                                       if st.get("state") == "filled" and float(st["price"]) > entry_p)
        if rec["age_days"] >= MAX_TRACK_DAYS:
            rec["status"] = "closed"
            rec["close_reason"] = "max_track_days_band_held"
            rec["closed_at"] = now_iso


# ----------------------------------------------------------- yeni takipler

def build_new_record(cand: dict[str, Any], price: float, now_iso: str) -> dict[str, Any] | None:
    adv = cand.get("advice") or {}
    try:
        levels = sorted(float(x) for x in adv["grid_levels"])
        rec: dict[str, Any] = {
            "symbol": cand["symbol"],
            "mode": cand.get("grid_mode") or "neutral",
            "risk_score": cand.get("risk_score"),
            "started_at": now_iso,
            "status": "active",
            "entry_price": float(price),
            "band_low": float(adv["grid_lower"]),
            "band_high": float(adv["grid_upper"]),
            "levels": levels,
            "step_pct": float(adv["spacing_pct"]),
            "per_level_notional": float(adv["per_level_notional_usdt"]),
            "stop_lower": float(adv["stop_lower"]),
            "stop_upper": float(adv["stop_upper"]),
            "est_open_days": adv.get("est_open_days"),
            "level_states": init_level_states(levels),
            "last_price": float(price),
            "last_eval_at": now_iso,
            "age_days": 0.0,
            "data_source": DATA_SOURCE,
            "engine_version": ENGINE_VERSION,
        }
    except (KeyError, TypeError, ValueError):
        return None
    reset_counters(rec)
    rec["last_price"] = float(price)
    cnt, notional, risk = open_inventory_stats(
        rec["level_states"], rec["entry_price"], rec["per_level_notional"],
        rec["stop_lower"], rec["stop_upper"])
    rec["open_fill_count"] = cnt
    rec["open_inventory_usdt"] = notional
    rec["open_inventory_risk_usdt"] = risk
    return rec


def add_new_candidates(active: list[dict[str, Any]], prices: dict[str, float], now_iso: str) -> None:
    doc = read_json(CANDIDATES, {})
    if not doc.get("ok"):
        return
    eligible = [
        c for c in (doc.get("candidates") or [])
        if c.get("grid_eligible") and isinstance(c.get("advice"), dict)
        and c["advice"].get("grid_levels")
    ]
    eligible.sort(key=lambda c: -float(c.get("risk_score") or 0.0))
    tracked = {r.get("symbol") for r in active}
    seen: set[str] = set()
    picked = 0
    for cand in eligible:
        sym = cand.get("symbol")
        if not sym or sym in seen:
            continue
        seen.add(sym)
        picked += 1
        if picked > TOP_N:
            break
        if sym in tracked:
            continue
        price = prices.get(str(sym).upper())
        if not price or price <= 0:
            continue
        rec = build_new_record(cand, price, now_iso)
        if rec is not None:
            active.append(rec)


# --------------------------------------------------------------- raporlama

def active_summary(rec: dict[str, Any]) -> dict[str, Any]:
    keys = ("symbol", "mode", "risk_score", "started_at", "age_days",
            "grid_count", "open_long_count", "open_short_count",
            "sim_round_trips", "sim_level_fills",
            "sim_grid_pnl_usdt", "sim_unrealized_pnl_usdt", "sim_total_pnl_usdt", "sim_net_usdt",
            "open_fill_count", "open_inventory_usdt", "open_inventory_risk_usdt",
            "band_low", "band_high", "status", "data_source")
    return {k: rec.get(k) for k in keys}


def closed_summary(rec: dict[str, Any]) -> dict[str, Any]:
    keys = ("symbol", "mode", "risk_score", "started_at", "closed_at", "close_reason",
            "age_days", "level_crossings", "sim_round_trips", "sim_grid_pnl_usdt",
            "sim_inventory_loss_usdt", "sim_net_usdt")
    return {k: rec.get(k) for k in keys}


def build_performance(active: list[dict[str, Any]], closed: list[dict[str, Any]], now_iso: str) -> dict[str, Any]:
    n = len(closed)
    nets = [float(r.get("sim_net_usdt") or 0.0) for r in closed]
    lifetimes = [float(r.get("age_days") or 0.0) for r in closed]
    successes = sum(1 for v in nets if v > 0.0)
    band_holds = sum(1 for r in closed if r.get("close_reason") == "max_track_days_band_held")
    total_inv = round(sum(float(r.get("open_inventory_usdt") or 0.0) for r in active), 4)
    total_inv_risk = round(sum(float(r.get("open_inventory_risk_usdt") or 0.0) for r in active), 4)
    total_open_fills = sum(int(r.get("open_fill_count") or 0) for r in active)
    total_grid_pnl = round(sum(float(r.get("sim_grid_pnl_usdt") or 0.0) for r in active), 4)
    total_unrealized = round(sum(float(r.get("sim_unrealized_pnl_usdt") or 0.0) for r in active), 4)
    total_pnl_active = round(total_grid_pnl + total_unrealized, 4)
    return {
        "schema_version": "grid_advice_performance_v1",
        "updated_at": now_iso,
        "signed_by": SIGNED_BY,
        "engine_version": ENGINE_VERSION,
        "active_count": len(active),
        "total_open_fill_count": total_open_fills,
        "total_grid_pnl_usdt": total_grid_pnl,
        "total_unrealized_pnl_usdt": total_unrealized,
        "total_pnl_active_usdt": total_pnl_active,
        "total_open_inventory_usdt": total_inv,
        "total_open_inventory_risk_usdt": total_inv_risk,
        "completed_count": n,
        "success_rate_pct": round(100.0 * successes / n, 2) if n else 0.0,
        "band_hold_rate_pct": round(100.0 * band_holds / n, 2) if n else 0.0,
        "avg_sim_net_usdt": round(sum(nets) / n, 4) if n else 0.0,
        "total_sim_net_usdt": round(sum(nets), 4),
        "avg_lifetime_days": round(sum(lifetimes) / n, 3) if n else 0.0,
        "promotion_gate": {"target_samples": 200, "current": n},
        "active": [active_summary(r) for r in active],
        "recent_closed": [closed_summary(r) for r in closed[-RECENT_CLOSED_N:]],
    }


# --------------------------------------------------------------------- dongu

def tick() -> dict[str, Any]:
    now = now_utc()
    now_iso = now.isoformat()
    try:
        prices = fetch_all_prices()
    except Exception as exc:
        return {"status": "price_fetch_failed", "error": str(exc)}
    if not prices:
        return {"status": "no_prices"}

    state = read_json(TRACKING, {"active": [], "closed": []})
    active_in = [r for r in (state.get("active") or []) if r.get("status") == "active"]
    closed = list(state.get("closed") or [])

    still_active: list[dict[str, Any]] = []
    for rec in active_in:
        try:
            evaluate_record(rec, prices, now, now_iso)
        except Exception:
            still_active.append(rec)
            continue
        (closed if rec.get("status") == "closed" else still_active).append(rec)

    add_new_candidates(still_active, prices, now_iso)
    closed = closed[-CLOSED_KEEP:]

    write_json_atomic(TRACKING, {
        "schema_version": "grid_advice_tracking_v1",
        "updated_at": now_iso,
        "engine_version": ENGINE_VERSION,
        "data_source": DATA_SOURCE,
        "active": still_active,
        "closed": closed,
    })
    write_json_atomic(PERFORMANCE, build_performance(still_active, closed, now_iso))
    return {"status": "ok", "active": len(still_active), "closed": len(closed), "prices": len(prices)}


def _stop(signum: int, _frame: Any) -> None:
    global _RUN
    _RUN = False


def main() -> int:
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    print(f"[{ENGINE_VERSION}] canli poller basladi, {POLL_SECONDS}sn dongu", flush=True)
    while _RUN:
        started = time.monotonic()
        result = tick()
        if result.get("status") != "ok":
            print(f"[{ENGINE_VERSION}] tick uyari: {json.dumps(result, ensure_ascii=False)}", flush=True)
        elapsed = time.monotonic() - started
        for _ in range(int(max(1.0, POLL_SECONDS - elapsed) * 10)):
            if not _RUN:
                break
            time.sleep(0.1)
    print(f"[{ENGINE_VERSION}] durduruldu", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
