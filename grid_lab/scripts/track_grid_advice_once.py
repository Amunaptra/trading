#!/usr/bin/env python3
"""Grid tavsiye takipcisi V0b: top-5 grid tavsiyelerinin kagit uzerinde takibi.

V0a'nin yerine gecer (ayni dosya adi, ayni cikti yollari). Kokten cozulen
tasarim hatasi: V0a her turda dokunuslari gecmisin tamamindan yeniden
hesapliyordu ve tek bar kaynagi collector'in bellek-ici onbellegiydi;
collector restart olunca sayaclar "sifirlanmis" gorunuyordu.

V0b tasarimi:
- Artimli watermark isleme: her kayitta last_bar_open_time (ms); her turda
  sadece bu degerden YENI kapali barlar islenir, sayaclar monoton artar.
- Cift bar kaynagi: birincil kaynak data_lake parquet (duckdb, 3-8 saat
  gecikmeli), taze kopru collector API (sadece closed=true ve parquet
  ufkundan yeni barlar). duckdb yoksa collector-only moda duser ve bunu
  warnings alaninda acikca raporlar (sessiz fallback yok).
- Gercek seviye-durum simulatoru: touches//2 sezgiseli yerine her grid
  seviyesi empty/filled durum makinesi olarak izlenir; round trip ancak
  fill + komsu seviyeden cikis gerceklesince sayilir. Ayni barda seviye
  basina en fazla bir durum gecisi (muhafazakar).
- Migrasyon/backfill: watermark alani olmayan eski (V0a) aktif kayitlar
  started_at'ten itibaren tum tarihten deterministik yeniden kurulur
  (rebuilt_at damgasi ile).
- Sema additive: mevcut alan adlari aynen korunur; yeni alanlar eklenir.

Uretici: Claude (Fable 5) - operator onayi ile, 2026-07-11
"""
from __future__ import annotations

import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import duckdb  # type: ignore
    HAS_DUCKDB = True
except Exception:  # ImportError dahil her sey: collector-only moda dus
    duckdb = None  # type: ignore
    HAS_DUCKDB = False

LAB = Path("/srv/ai-server/trading/grid_lab")
CANDIDATES = LAB / "runtime" / "grid_candidates.json"
TRACKING = LAB / "runtime" / "grid_advice_tracking.json"
PERFORMANCE = LAB / "runtime" / "grid_advice_performance.json"
COLLECTOR = "http://127.0.0.1:8000"
PARQUET_GLOB = (
    "/srv/ai-server/trading/data_lake/parquet/binance_um/klines/"
    "symbol={symbol}/timeframe=15m/**/*.parquet"
)

FEE_RT_PCT = 0.04          # round-trip komisyon (%)
MAX_TRACK_DAYS = 7.0       # kagit takip suresi
TOP_N = 5                  # takibe alinacak aday sayisi
BAR_MS = 15 * 60 * 1000    # 15m bar suresi (ms)
GAP_FACTOR = 2             # ardisik bar farki > 2 bar ise gap
CLOSED_KEEP = 500          # closed listesi kirpma siniri
RECENT_CLOSED_N = 20       # performance icinde gosterilen son kapanislar
ENGINE_VERSION = "grid_tracker_v0b_20260711"
SIGNED_BY = "Claude (Fable 5) - operator onayi ile"
DATA_SOURCE = "parquet+collector" if HAS_DUCKDB else "collector_only"

Bar = tuple[int, float, float]  # (open_time_ms, high, low)


# ---------------------------------------------------------------- yardimcilar

def parse_iso(ts: str) -> datetime:
    """ISO zaman damgasini timezone-aware UTC datetime'a cevirir."""
    dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def iso_to_ms(ts: str) -> int:
    return int(parse_iso(ts).timestamp() * 1000)


def load_json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write_json_atomic(path: Path, obj: dict[str, Any]) -> None:
    """tmp dosyaya yaz, atomic replace ile tasi (yarim dosya birakma)."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=True, indent=2), encoding="utf-8")
    tmp.replace(path)


# ---------------------------------------------------------------- bar kaynagi

def fetch_parquet_bars(con: Any, symbol: str, after_ms: int,
                       warnings: list[str]) -> list[Bar]:
    """Birincil kaynak: data_lake parquet. Sadece watermark sonrasi barlar.

    DIKKAT: open_dt kolonu ASLA secilmez (pytz bagimliligi ModuleNotFoundError
    patlatiyor). Parametreli sorgu, sayisal kolonlar cast edilir.
    """
    path = PARQUET_GLOB.format(symbol=symbol)
    sql = (
        "select cast(open_time as bigint), cast(high as double), "
        "cast(low as double) "
        f"from read_parquet('{path}') where open_time > ? order by open_time"
    )
    try:
        rows = con.execute(sql, [after_ms]).fetchall()
        return [(int(r[0]), float(r[1]), float(r[2])) for r in rows]
    except Exception as exc:
        warnings.append(f"parquet_read_failed:{symbol}:{exc.__class__.__name__}")
        return []


def fetch_collector_bars(symbol: str, warnings: list[str]) -> list[dict[str, Any]]:
    """Taze kopru: collector API'den son 700 bar (ham, filtre cagiranin isi)."""
    url = (f"{COLLECTOR}/ws-collector/bars?symbol={symbol}"
           f"&timeframe=15m&limit=700")
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return list(data.get("bars") or [])
    except Exception as exc:
        warnings.append(f"collector_fetch_failed:{symbol}:{exc.__class__.__name__}")
        return []


def load_new_bars(symbol: str, after_ms: int, con: Any,
                  warnings: list[str]) -> list[Bar]:
    """Parquet (birincil) + collector (kopru) birlesimi, dedupe + sirali.

    Collector'dan sadece closed=true VE parquet ufkundan (pq_max) yeni barlar
    alinir; boylece parquet gecikmesi taze barlarla kapatilir.
    """
    merged: dict[int, tuple[float, float]] = {}
    pq_max = after_ms
    if con is not None:
        for ot, high, low in fetch_parquet_bars(con, symbol, after_ms, warnings):
            merged[ot] = (high, low)
            if ot > pq_max:
                pq_max = ot
    for raw in fetch_collector_bars(symbol, warnings):
        if not raw.get("closed"):
            continue  # acik bar islenmez (watermark monotonlugu bozulmasin)
        try:
            ot = int(raw["open_time"])
            high = float(raw["high"])
            low = float(raw["low"])
        except (KeyError, TypeError, ValueError):
            continue
        if ot <= pq_max:
            continue
        merged[ot] = (high, low)
    return [(ot, merged[ot][0], merged[ot][1]) for ot in sorted(merged)]


# ------------------------------------------------------------ kayit yonetimi

def init_level_states(levels: list[float]) -> dict[str, dict[str, Any]]:
    """Tum seviyeler empty baslar; anahtar artan fiyat sirasinda indekstir."""
    ordered = sorted(float(p) for p in levels)
    return {str(i): {"price": p, "state": "empty"} for i, p in enumerate(ordered)}


def reset_counters(rec: dict[str, Any]) -> None:
    rec["touches"] = 0
    rec["sim_round_trips"] = 0
    rec["sim_level_fills"] = 0
    rec["sim_grid_pnl_usdt"] = 0.0
    rec["sim_inventory_loss_usdt"] = 0.0
    rec["sim_net_usdt"] = 0.0
    rec["gap_count"] = 0
    rec["min_low"] = None
    rec["max_high"] = None


def ensure_v0b_fields(rec: dict[str, Any], now_iso: str) -> None:
    """Migrasyon/backfill: V0a kaydinda watermark yoksa sifirdan kur.

    V0a sayaclari durumsuz hesaplandigi icin bozuk kabul edilir; started_at'e
    kurulan watermark ile TUM tarih yeniden islenir (LDO onarimi).
    """
    if "last_bar_open_time" not in rec:
        rec["last_bar_open_time"] = iso_to_ms(rec["started_at"])
        rec["level_states"] = init_level_states(rec.get("levels") or [])
        reset_counters(rec)
        rec["rebuilt_at"] = now_iso
        return
    # Idempotent varsayilanlar (yarim kalmis eski calisma vb.)
    rec.setdefault("level_states", init_level_states(rec.get("levels") or []))
    rec.setdefault("touches", 0)
    rec.setdefault("sim_round_trips", 0)
    rec.setdefault("sim_level_fills", 0)
    rec.setdefault("sim_grid_pnl_usdt", 0.0)
    rec.setdefault("sim_inventory_loss_usdt", 0.0)
    rec.setdefault("sim_net_usdt", 0.0)
    rec.setdefault("gap_count", 0)
    rec.setdefault("min_low", None)
    rec.setdefault("max_high", None)


def close_record(rec: dict[str, Any], reason: str, now_iso: str) -> None:
    rec["status"] = "closed"
    rec["close_reason"] = reason
    rec["closed_at"] = now_iso


def inventory_loss_usdt(states: dict[str, dict[str, Any]], entry: float,
                        per_level: float, stop_lower: float,
                        stop_upper: float) -> float:
    """Stop kirilinca filled seviyelerin stopta kapanma maliyeti."""
    loss = 0.0
    for st in states.values():
        if st.get("state") != "filled":
            continue
        level = float(st["price"])
        if level <= 0:
            continue
        if level < entry:   # alt merdiven (long envanter)
            loss += per_level * (level - stop_lower) / level
        elif level > entry:  # ust merdiven (short envanter)
            loss += per_level * (stop_upper - level) / level
    return loss


def open_inventory_stats(states: dict[str, dict[str, Any]], entry: float,
                         per_level: float, stop_lower: float,
                         stop_upper: float) -> tuple[int, float, float]:
    """Su an dolu (filled) seviyelerin sayisi, notional'i ve stop SIMDI
    kirilirsa olusacak kayip (inventory_loss_usdt ile ayni mantik,
    canli envanter gorunurlugu icin). Round-trip beklerken duran
    pozisyon boyutunu gosterir - operator talebi 2026-07-13."""
    count = sum(1 for st in states.values() if st.get("state") == "filled")
    notional = round(count * per_level, 6)
    risk = round(inventory_loss_usdt(states, entry, per_level, stop_lower, stop_upper), 6)
    return count, notional, risk


# --------------------------------------------------------------- simulasyon

def simulate_new_bars(rec: dict[str, Any], bars: list[Bar],
                      now_iso: str) -> None:
    """Seviye-durum makinesi: yeni kapali barlari kronolojik isler.

    Kurallar:
    - entry_price altindaki seviyeler ALIM merdiveni, ustundekiler SATIM
      merdiveni (neutral/long_biased/short_biased icin ayni mekanik; bant
      zaten moda gore kurulmus).
    - Ayni barda bir seviye icin EN FAZLA BIR durum gecisi (fill VEYA cikis);
      tek genis barin yuzlerce RT saydirmasi engellenir.
    - Bar icinde once seviye gecisleri, sonra stop kontrolu islenir; stop
      kiran barda dolan seviyeler envanter kaybina dahil olur (muhafazakar).
    - Kapanis barindan SONRAKI barlar islenmez.
    """
    states = rec["level_states"]
    order = sorted(states.keys(), key=int)
    prices = [float(states[k]["price"]) for k in order]
    entry = float(rec["entry_price"])
    per_level = float(rec["per_level_notional"])
    stop_lower = float(rec["stop_lower"])
    stop_upper = float(rec["stop_upper"])
    prev_open = int(rec.get("last_bar_open_time") or 0)

    for open_time, high, low in bars:
        # Gap tespiti: sadece kayit, asla reset
        if prev_open and (open_time - prev_open) > GAP_FACTOR * BAR_MS:
            rec["gap_count"] = int(rec.get("gap_count") or 0) + 1
        prev_open = open_time
        rec["last_bar_open_time"] = open_time

        # Kumulatif ekstremler
        rec["min_low"] = low if rec.get("min_low") is None else min(float(rec["min_low"]), low)
        rec["max_high"] = high if rec.get("max_high") is None else max(float(rec["max_high"]), high)

        # touches: uyumluluk sayaci (karne artik RT'yi seviye-makinesinden alir)
        for price in prices:
            if low <= price <= high:
                rec["touches"] = int(rec["touches"]) + 1

        # Seviye gecisleri (seviye basina en fazla bir gecis; elif bunu garanti eder)
        for i, key in enumerate(order):
            st = states[key]
            level = prices[i]
            if level < entry:
                # Alim merdiveni: empty -> fill (low <= L); filled -> ust komsu
                # seviyeden satis (high >= L_up) ile round trip
                if st["state"] == "empty":
                    if low <= level:
                        st["state"] = "filled"
                        rec["sim_level_fills"] = int(rec["sim_level_fills"]) + 1
                elif i + 1 < len(prices) and high >= prices[i + 1]:
                    gross_pct = (prices[i + 1] - level) / level * 100.0
                    rec["sim_grid_pnl_usdt"] = float(rec["sim_grid_pnl_usdt"]) + \
                        per_level * (gross_pct - FEE_RT_PCT) / 100.0
                    rec["sim_round_trips"] = int(rec["sim_round_trips"]) + 1
                    st["state"] = "empty"
            elif level > entry:
                # Satis merdiveni: empty -> fill (high >= L); filled -> alt komsu
                # seviyeden geri alim (low <= L_dn) ile round trip
                if st["state"] == "empty":
                    if high >= level:
                        st["state"] = "filled"
                        rec["sim_level_fills"] = int(rec["sim_level_fills"]) + 1
                elif i - 1 >= 0 and low <= prices[i - 1]:
                    gross_pct = (level - prices[i - 1]) / level * 100.0
                    rec["sim_grid_pnl_usdt"] = float(rec["sim_grid_pnl_usdt"]) + \
                        per_level * (gross_pct - FEE_RT_PCT) / 100.0
                    rec["sim_round_trips"] = int(rec["sim_round_trips"]) + 1
                    st["state"] = "empty"
            # level == entry: fill hedefi degil, sadece komsu cikis fiyati

        # Stop kontrolu: kirilirsa envanter kaybi hesaplanir, kayit kapanir
        if low <= stop_lower or high >= stop_upper:
            reason = "stop_lower_break" if low <= stop_lower else "stop_upper_break"
            loss = inventory_loss_usdt(states, entry, per_level,
                                       stop_lower, stop_upper)
            rec["sim_inventory_loss_usdt"] = float(rec["sim_inventory_loss_usdt"]) + loss
            close_record(rec, reason, now_iso)
            break  # kapanis barindan sonraki barlar islenmez

    rec["sim_grid_pnl_usdt"] = round(float(rec["sim_grid_pnl_usdt"]), 6)
    rec["sim_inventory_loss_usdt"] = round(float(rec["sim_inventory_loss_usdt"]), 6)


def evaluate_record(rec: dict[str, Any], con: Any, now: datetime,
                    now_iso: str, warnings: list[str]) -> None:
    """Tek kaydi degerlendirir: migrasyon + yeni barlar + yas/stop kapanisi."""
    ensure_v0b_fields(rec, now_iso)
    bars = load_new_bars(rec["symbol"], int(rec["last_bar_open_time"]),
                         con, warnings)
    if bars:
        simulate_new_bars(rec, bars, now_iso)
    rec["last_eval_at"] = now_iso
    rec["age_days"] = round(
        (now - parse_iso(rec["started_at"])).total_seconds() / 86400.0, 3)
    rec["sim_net_usdt"] = round(
        float(rec["sim_grid_pnl_usdt"]) - float(rec["sim_inventory_loss_usdt"]), 6)
    rec["data_source"] = DATA_SOURCE
    rec["engine_version"] = ENGINE_VERSION
    if rec.get("status") == "active":
        count, notional, risk = open_inventory_stats(
            rec["level_states"], float(rec["entry_price"]), float(rec["per_level_notional"]),
            float(rec["stop_lower"]), float(rec["stop_upper"]))
        rec["open_fill_count"] = count
        rec["open_inventory_usdt"] = notional
        rec["open_inventory_risk_usdt"] = risk
    if rec.get("status") == "active" and rec["age_days"] >= MAX_TRACK_DAYS:
        close_record(rec, "max_track_days_band_held", now_iso)


# ----------------------------------------------------------- yeni takipler

def pick_new_candidates(candidates: list[dict[str, Any]],
                        active_symbols: set[str]) -> list[dict[str, Any]]:
    """V0a ile ayni secim: grid_eligible + risk_score AZALAN sirali (yuksek
    skor = daha iyi aday), sembol dedupe, top-5; zaten takipte olanlar atlanir."""
    eligible = [
        c for c in candidates
        if c.get("grid_eligible")
        and isinstance(c.get("advice"), dict)
        and c["advice"].get("grid_levels")
        and float(c.get("last_price") or 0.0) > 0.0
    ]
    eligible.sort(key=lambda c: -float(c.get("risk_score") or 0.0))
    top: list[dict[str, Any]] = []
    seen: set[str] = set()
    for cand in eligible:
        sym = cand.get("symbol")
        if not sym or sym in seen:
            continue
        seen.add(sym)
        top.append(cand)
        if len(top) >= TOP_N:
            break
    return [c for c in top if c["symbol"] not in active_symbols]


def build_new_record(cand: dict[str, Any], now: datetime,
                     now_iso: str) -> dict[str, Any] | None:
    """Yeni takip kaydi: V0a alanlari + V0b watermark/level_states init."""
    adv = cand["advice"]
    try:
        levels = sorted(float(x) for x in adv["grid_levels"])
        rec: dict[str, Any] = {
            "symbol": cand["symbol"],
            "mode": cand.get("grid_mode") or "neutral",
            "risk_score": cand.get("risk_score"),
            "started_at": now_iso,
            "status": "active",
            "entry_price": float(cand["last_price"]),
            "band_low": float(adv["grid_lower"]),
            "band_high": float(adv["grid_upper"]),
            "levels": levels,
            "step_pct": float(adv["spacing_pct"]),
            "per_level_notional": float(adv["per_level_notional_usdt"]),
            "stop_lower": float(adv["stop_lower"]),
            "stop_upper": float(adv["stop_upper"]),
            "est_open_days": adv.get("est_open_days"),
            "last_bar_open_time": int(now.timestamp() * 1000),
            "level_states": init_level_states(levels),
            "last_eval_at": now_iso,
            "age_days": 0.0,
            "data_source": DATA_SOURCE,
            "engine_version": ENGINE_VERSION,
        }
    except (KeyError, TypeError, ValueError):
        return None  # eksik/bozuk advice: aday atlanir
    reset_counters(rec)
    return rec


# --------------------------------------------------------------- raporlama

def active_summary(rec: dict[str, Any]) -> dict[str, Any]:
    return {
        "symbol": rec.get("symbol"),
        "mode": rec.get("mode"),
        "risk_score": rec.get("risk_score"),
        "started_at": rec.get("started_at"),
        "age_days": rec.get("age_days"),
        "touches": rec.get("touches"),
        "sim_round_trips": rec.get("sim_round_trips"),
        "sim_level_fills": rec.get("sim_level_fills"),
        "sim_grid_pnl_usdt": rec.get("sim_grid_pnl_usdt"),
        "sim_net_usdt": rec.get("sim_net_usdt"),
        "open_fill_count": rec.get("open_fill_count"),
        "open_inventory_usdt": rec.get("open_inventory_usdt"),
        "open_inventory_risk_usdt": rec.get("open_inventory_risk_usdt"),
        "band_low": rec.get("band_low"),
        "band_high": rec.get("band_high"),
        "status": rec.get("status"),
        "gap_count": rec.get("gap_count"),
        "data_source": rec.get("data_source"),
    }


def closed_summary(rec: dict[str, Any]) -> dict[str, Any]:
    return {
        "symbol": rec.get("symbol"),
        "mode": rec.get("mode"),
        "risk_score": rec.get("risk_score"),
        "started_at": rec.get("started_at"),
        "closed_at": rec.get("closed_at"),
        "close_reason": rec.get("close_reason"),
        "age_days": rec.get("age_days"),
        "sim_round_trips": rec.get("sim_round_trips"),
        "sim_grid_pnl_usdt": rec.get("sim_grid_pnl_usdt"),
        "sim_net_usdt": rec.get("sim_net_usdt"),
        "sim_inventory_loss_usdt": rec.get("sim_inventory_loss_usdt"),
    }


def build_performance(active: list[dict[str, Any]], closed: list[dict[str, Any]],
                      warnings: list[str], now_iso: str) -> dict[str, Any]:
    prev = load_json(PERFORMANCE) or {}
    n = len(closed)
    nets = [float(r.get("sim_net_usdt") or 0.0) for r in closed]
    lifetimes = [float(r.get("age_days") or 0.0) for r in closed]
    successes = sum(1 for v in nets if v > 0.0)
    band_holds = sum(1 for r in closed
                     if r.get("close_reason") == "max_track_days_band_held")
    total_open_inventory = round(sum(float(r.get("open_inventory_usdt") or 0.0) for r in active), 4)
    total_open_inventory_risk = round(sum(float(r.get("open_inventory_risk_usdt") or 0.0) for r in active), 4)
    perf: dict[str, Any] = {
        "schema_version": prev.get("schema_version", "grid_advice_performance_v1"),
        "updated_at": now_iso,
        "signed_by": SIGNED_BY,
        "engine_version": ENGINE_VERSION,
        "active_count": len(active),
        "total_open_inventory_usdt": total_open_inventory,
        "total_open_inventory_risk_usdt": total_open_inventory_risk,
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
    if warnings:
        perf["warnings"] = warnings
    return perf


# --------------------------------------------------------------------- main

def main() -> None:
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    warnings: list[str] = []
    if not HAS_DUCKDB:
        # Sessiz fallback yasak: mod dususu cikti json'larina yazilir
        warnings.append("duckdb_unavailable_collector_only")

    tracking = load_json(TRACKING) or {}
    prev_active = [r for r in (tracking.get("active") or [])
                   if r.get("status") == "active"]
    closed: list[dict[str, Any]] = list(tracking.get("closed") or [])

    con = duckdb.connect() if HAS_DUCKDB else None  # in-memory, tek baglanti
    still_active: list[dict[str, Any]] = []
    for rec in prev_active:
        try:
            evaluate_record(rec, con, now, now_iso, warnings)
        except Exception as exc:
            # Tek kayit hatasi turu dusurmesin; kayit dokunulmadan tasinir
            warnings.append(f"eval_failed:{rec.get('symbol')}:{exc.__class__.__name__}")
        if rec.get("status") == "closed":
            closed.append(rec)
        else:
            still_active.append(rec)
    if con is not None:
        con.close()

    # Yeni top-5 girislerini takibe al
    cand_doc = load_json(CANDIDATES) or {}
    if cand_doc.get("ok"):
        active_symbols = {r.get("symbol") for r in still_active}
        for cand in pick_new_candidates(cand_doc.get("candidates") or [],
                                        active_symbols):
            rec = build_new_record(cand, now, now_iso)
            if rec is not None:
                still_active.append(rec)

    closed = closed[-CLOSED_KEEP:]
    warnings = list(dict.fromkeys(warnings))  # dedupe, sira korunur

    tracking["updated_at"] = now_iso
    tracking["engine_version"] = ENGINE_VERSION
    tracking["data_source"] = DATA_SOURCE
    tracking["active"] = still_active
    tracking["closed"] = closed
    tracking.pop("warnings", None)
    if warnings:
        tracking["warnings"] = warnings
    write_json_atomic(TRACKING, tracking)

    perf = build_performance(still_active, closed, warnings, now_iso)
    write_json_atomic(PERFORMANCE, perf)

    print(f"[{ENGINE_VERSION}] active={len(still_active)} closed={len(closed)} "
          f"source={DATA_SOURCE} warnings={len(warnings)}")


if __name__ == "__main__":
    main()
