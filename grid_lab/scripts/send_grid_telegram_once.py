#!/usr/bin/env python3
"""Grid Lab Telegram bildirici - top 5 tavsiye listesi.

Kurallar:
- Gunde bir kez (Istanbul gunu) tam liste gonderilir (gunluk ozet).
- Gun icinde top-5 (sembol+mod sirali) DEGISIRSE guncelleme gonderilir.
- Degisiklik yoksa susar. Bayat/hatali aday dosyasinda gondermez.
Emir acmaz; salt bildirim. Uretici: Claude (Fable 5) - operator onayi ile, 2026-07-09
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

LAB = Path("/srv/ai-server/trading/grid_lab")
CANDIDATES = LAB / "runtime" / "grid_candidates.json"
CONFIG = LAB / "config" / "telegram.json"
STATE = LAB / "runtime" / "telegram_state.json"
PERFORMANCE = LAB / "runtime" / "grid_advice_performance.json"
IST = timezone(timedelta(hours=3))
STALE_SECONDS = 35 * 60


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def esc(s) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def fnum(v, digits=6):
    try:
        f = float(v)
    except Exception:
        return "-"
    return f"{f:.{digits}f}".rstrip("0").rstrip(".")


def build_message(doc: dict, top: list[dict], daily: bool) -> str:
    g = doc.get("global_context") or {}
    now_ist = datetime.now(IST).strftime("%d.%m.%Y %H:%M")
    mod_gorsel = {
        "neutral": ("⚖️", "NÖTR"),
        "long_biased": ("🟢", "LONG eğilimli"),
        "short_biased": ("🔴", "SHORT eğilimli"),
    }
    bias = str(g.get("market_bias") or "-").upper()
    bias_ico = "🔻" if bias == "SHORT" else "🔺" if bias == "LONG" else "➖"
    sep = "──────────────────"

    lines = []
    lines.append("📊 <b>GRID LAB — Günlük Top 5</b>" if daily else "🔄 <b>GRID LAB — Liste Güncellendi</b>")
    lines.append(f"🕐 {now_ist}  {bias_ico} Piyasa: <b>{esc(bias)}</b>")
    lines.append(f"🎯 Uygun aday: <b>{doc.get('eligible_count')}</b> / {doc.get('universe_count')} taranan")

    for i2, c in enumerate(top, 1):
        a = c.get("advice") or {}
        ico, mod = mod_gorsel.get(str(c.get("grid_mode")), ("❔", "?"))
        step = "geometrik" if a.get("step_type") == "geometric" else "aritmetik"
        net = a.get("per_step_net_pct_maker")
        try:
            net_ico = "✅" if float(net) > 0.1 else "⚠️"
        except Exception:
            net_ico = "⚠️"
        lines.append(sep)
        lines.append(f"<b>{i2}. {esc(c.get('symbol'))}</b>  {ico} {mod}  ⭐ <b>{fnum(c.get('risk_score'), 2)}</b>")
        lines.append(f"📐 Bant: <code>{fnum(a.get('grid_lower'))}</code> → <code>{fnum(a.get('grid_upper'))}</code>")
        lines.append(f"🪜 {a.get('grid_count')} seviye · {step} · adım %{fnum(a.get('spacing_pct'), 2)} {net_ico} net %{fnum(net, 2)}")
        lines.append(f"⚙️ {a.get('suggested_leverage')}x · pozisyon {fnum(a.get('suggested_notional_usdt'), 0)}$ · marjin {fnum(a.get('required_margin_usdt'), 0)}$ · ~{fnum(a.get('est_open_days'), 1)} gün")
        stop_satiri = f"🛑 Stop: <code>{fnum(a.get('stop_lower'))}</code> / <code>{fnum(a.get('stop_upper'))}</code> · maks zarar <b>{fnum(a.get('est_max_loss_usdt'), 1)}$</b>"
        if a.get("trail_up"):
            stop_satiri += f" · trail ↑ <code>{fnum(a.get('trail_up_trigger'))}</code>"
        elif a.get("trail_down"):
            stop_satiri += f" · trail ↓ <code>{fnum(a.get('trail_down_trigger'))}</code>"
        lines.append(stop_satiri)

    if daily:
        lines.extend(karne_bolumu())
    lines.append(sep)
    lines.append("<i>💡 Tavsiye sinyalidir — otomatik emir açılmaz. Maker-only varsayımı.</i>")
    return "\n".join(lines)


def karne_bolumu() -> list[str]:
    """V0b karnesinden kompakt ozet satirlari (sadece gunluk mesajda)."""
    perf = read_json(PERFORMANCE, {})
    if not perf or perf.get("completed_count") is None:
        return []
    sep = "──────────────────"
    n = perf.get("completed_count") or 0
    sr = perf.get("success_rate_pct")
    bh = perf.get("band_hold_rate_pct")
    avg = perf.get("avg_sim_net_usdt")
    gate = perf.get("promotion_gate") or {}
    lines = [sep, "📈 <b>Tavsiye Karnesi</b> (V0b simülasyon)"]
    lines.append(
        f"✅ {perf.get('active_count')} aktif · {n} tamam · başarı %{fnum(sr, 1)}"
        f" · bant %{fnum(bh, 1)} · ort net {fnum(avg, 2)}$"
    )
    lines.append(f"🚪 Terfi kapısı: <b>{gate.get('current', 0)}/{gate.get('target_samples', 200)}</b>")
    gk = perf.get("total_grid_pnl_usdt"); un = perf.get("total_unrealized_pnl_usdt"); tp = perf.get("total_pnl_active_usdt")
    if tp is not None:
        lines.append(f"💰 Grid kârı: {fnum(gk,2)}$ + gerçekleşmemiş: {fnum(un,2)}$ = TOPLAM: {fnum(tp,2)}$")
    inv = perf.get("total_open_inventory_usdt"); inv_risk = perf.get("total_open_inventory_risk_usdt")
    if inv is not None:
        lines.append(f"📦 Açık envanter: {fnum(inv, 2)}$ · stopta risk: {fnum(inv_risk, 2)}$")
    aktifler = sorted(
        (a for a in (perf.get("active") or []) if a.get("sim_net_usdt") is not None),
        key=lambda a: -float(a.get("sim_net_usdt") or 0),
    )[:3]
    if aktifler:
        en_iyi = " · ".join(
            f"{esc(a.get('symbol'))} {fnum(a.get('sim_net_usdt'), 2)}$ ({a.get('sim_round_trips') or 0} RT)"
            for a in aktifler
        )
        lines.append(f"🏆 En iyi aktifler: {en_iyi}")
    if perf.get("warnings"):
        lines.append(f"⚠️ uyarı: {esc(', '.join(perf['warnings'][:3]))}")
    return lines


def send(cfg: dict, text: str) -> dict:
    url = f"https://api.telegram.org/bot{cfg['token']}/sendMessage"
    data = urllib.parse.urlencode({
        "chat_id": cfg["chat_id"],
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }).encode()
    req = urllib.request.Request(url, data=data)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode())


def main() -> int:
    cfg = read_json(CONFIG, {})
    if not cfg.get("token") or not cfg.get("chat_id"):
        print(json.dumps({"status": "skip", "reason": "telegram_config_missing"}))
        return 0
    doc = read_json(CANDIDATES, {})
    if not doc.get("ok"):
        print(json.dumps({"status": "skip", "reason": "candidates_not_ok"}))
        return 0
    try:
        gen = datetime.fromisoformat(str(doc.get("generated_at")).replace("Z", "+00:00"))
        age = (datetime.now(timezone.utc) - gen).total_seconds()
    except Exception:
        age = None
    if age is None or age > STALE_SECONDS:
        print(json.dumps({"status": "skip", "reason": f"candidates_stale_age_{age}"}))
        return 0

    top_n = int(cfg.get("top_n", 5))
    eligible = [c for c in (doc.get("candidates") or []) if c.get("grid_eligible")]
    eligible.sort(key=lambda c: -(c.get("risk_score") or 0))
    top = eligible[:top_n]
    fingerprint = [f"{c.get('symbol')}|{c.get('grid_mode')}" for c in top]

    state = read_json(STATE, {})
    today_ist = datetime.now(IST).strftime("%Y-%m-%d")
    daily_needed = state.get("last_daily_date") != today_ist
    changed = state.get("last_fingerprint") != fingerprint

    if not daily_needed and not changed:
        print(json.dumps({"status": "skip", "reason": "no_change"}))
        return 0
    if not top:
        # gunluk ozet bos liste bile olsa bilgi verir; gun ici bos degisimde susar
        if not daily_needed:
            print(json.dumps({"status": "skip", "reason": "empty_top_intraday"}))
            return 0
        text = f"📊 <b>Grid Lab — Günlük Top 5</b>\nŞu an grid'e uygun sembol yok ({doc.get('universe_count')} tarandı)."
    else:
        text = build_message(doc, top, daily_needed)

    resp = send(cfg, text)
    ok = bool(resp.get("ok"))
    if ok:
        state = {
            "last_daily_date": today_ist if (daily_needed or state.get("last_daily_date") == today_ist) else state.get("last_daily_date"),
            "last_fingerprint": fingerprint,
            "last_sent_at": datetime.now(timezone.utc).isoformat(),
            "last_kind": "daily" if daily_needed else "update",
        }
        if daily_needed:
            state["last_daily_date"] = today_ist
        tmp = STATE.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(STATE)
    print(json.dumps({"status": "sent" if ok else "error", "kind": "daily" if daily_needed else "update",
                      "top": fingerprint, "telegram_ok": ok}))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
