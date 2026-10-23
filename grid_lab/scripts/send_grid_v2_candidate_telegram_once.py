#!/usr/bin/env python3
"""Post each fresh Grid V2 candidate epoch to Telegram exactly once."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


LAB = Path("/srv/ai-server/trading/grid_lab")
CANDIDATES = LAB / "runtime" / "grid_candidates_v2.json"
STATE = LAB / "runtime" / "grid_v2_candidate_telegram_state.json"
POLICY = LAB / "config" / "grid_v2_candidate_telegram.json"
TELEGRAM = LAB / "config" / "telegram.json"
IST = timezone(timedelta(hours=3))

REASON_LABELS = {
    "atr_too_low": "oynaklik grid icin dusuk",
    "near_15m_range_edge": "15 dk band kenarina fazla yakin",
    "spread_too_wide": "spread fazla genis",
    "near_1h_range_edge": "1 saat band kenarina fazla yakin",
    "insufficient_collector_15m_bars": "collector 15 dk mum verisi yetersiz",
    "chronos_strong_direction_long": "Chronos guclu long trend goruyor",
    "chronos_strong_direction_short": "Chronos guclu short trend goruyor",
    "strong_4h_trend": "4 saatlik trend grid icin fazla guclu",
    "trend_engine_active_position_or_plan": "baska motorun aktif pozisyonu/plani var",
    "atr_explosive": "oynaklik grid icin asiri yuksek",
    "signal_breakout_active": "aktif kirilim sinyali var",
    "collector_price_breakout": "collector fiyat kirilimi goruyor",
    "directional_1h_momentum": "1 saatlik yonlu momentum guclu",
    "symbol_rule_quantization_failed": "borsa miktar/fiyat adimi plana uymadi",
    "capital_budget_below_exchange_grid_min": "sermaye borsa minimum grid tutarinin altinda",
}

RANK_BADGES = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]
BREADTH_LABELS = {
    "alt_relative_strength": "Altcoinler görece güçlü",
    "mixed_breadth": "Piyasa katılımı karışık",
    "broad_strength": "Piyasa katılımı güçlü",
    "broad_weakness": "Piyasa katılımı zayıf",
}
REGIME_LABELS = {
    "mixed_regime_watch": "Karışık rejim, dikkatli seçim",
    "range_regime": "Yatay piyasa",
    "trend_regime": "Trend piyasası",
}


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json_atomic(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def parse_time(value: Any) -> float | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def finite(value: Any, default: float = 0.0) -> float:
    try:
        number = float(value)
        return number if math.isfinite(number) else default
    except (TypeError, ValueError):
        return default


def number(value: Any, digits: int = 6) -> str:
    try:
        text = f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return "-"
    return text.rstrip("0").rstrip(".")


def epoch_fingerprint(document: dict[str, Any]) -> str:
    eligible = []
    for candidate in document.get("candidates") or []:
        if candidate.get("grid_eligible"):
            eligible.append({
                "symbol": candidate.get("symbol"),
                "status": candidate.get("status"),
                "scores": candidate.get("scores"),
                "advice": candidate.get("advice"),
            })
    payload = {
        "schema_version": document.get("schema_version"),
        "generated_at": document.get("generated_at"),
        "status": document.get("status"),
        "eligible": eligible,
    }
    encoded = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def eligible_candidates(document: dict[str, Any]) -> list[dict[str, Any]]:
    rows = [row for row in document.get("candidates") or [] if row.get("grid_eligible")]
    return sorted(rows, key=lambda row: -finite((row.get("scores") or {}).get("opportunity_score")))


def candidate_block(index: int, candidate: dict[str, Any]) -> str:
    advice = candidate.get("advice") or {}
    scores = candidate.get("scores") or {}
    symbol = html.escape(str(candidate.get("symbol") or "-"))
    badge = RANK_BADGES[index - 1] if index <= len(RANK_BADGES) else f"▪️ {index}."
    return "\n".join([
        f"{badge} <b>{symbol}</b>    ⭐ <b>{finite(scores.get('opportunity_score')):.3f}</b>",
        f"📍 <b>Bant</b>  <code>{number(advice.get('grid_lower'))}</code> → <code>{number(advice.get('grid_upper'))}</code>",
        f"🧱 <b>{advice.get('grid_count') or '-'} grid</b>  •  net/adım <b>%{finite(advice.get('expected_net_step_pct')):.2f}</b>",
        f"💰 <b>{number(advice.get('margin_budget_usdt'), 1)} USDT</b> × {advice.get('suggested_leverage') or '-'}x = {number(advice.get('suggested_notional_usdt'), 1)} USDT notional",
        f"🎯 Tur beklentisi <b>+{finite(advice.get('expected_net_per_roundtrip_usdt')):.3f} USDT</b>  •  azami risk <b>-{finite(advice.get('estimated_max_loss_usdt')):.2f} USDT</b>",
        f"🛡 Stop  <code>{number(advice.get('stop_lower'))}</code> / <code>{number(advice.get('stop_upper'))}</code>",
    ])


def reason_summary(document: dict[str, Any], limit: int) -> str:
    reasons = document.get("reason_summary") or {}
    blocked = [(reason, int(count)) for reason, count in reasons.items() if reason != "collector_evaluation_ok_live_admission_pending"]
    blocked.sort(key=lambda item: (-item[1], item[0]))
    return " · ".join(f"{REASON_LABELS.get(reason, reason)}: {count}" for reason, count in blocked[:limit])


def build_message_chunks(document: dict[str, Any], max_chars: int, reason_limit: int) -> list[str]:
    generated = parse_time(document.get("generated_at"))
    generated_text = datetime.fromtimestamp(generated, IST).strftime("%d.%m.%Y %H:%M") if generated else "-"
    context = document.get("global_context") or {}
    rows = eligible_candidates(document)
    healthy = document.get("status") == "ok"
    status = "🟢 Sağlıklı" if healthy else "🟡 Kısmi veri"
    bias = str(context.get("market_bias") or "-").upper()
    bias_icon = "🔻" if bias == "SHORT" else "🔺" if bias == "LONG" else "↔️"
    breadth = BREADTH_LABELS.get(str(context.get("breadth_state")), str(context.get("breadth_state") or "-"))
    regime = REGIME_LABELS.get(str(context.get("regime_forecast")), str(context.get("regime_forecast") or "-"))
    header = "\n".join([
        "📊 <b>GRID V2  •  YENİ TAVSİYELER</b>",
        f"🕒 {generated_text}    {status}",
        "",
        f"{bias_icon} Piyasa <b>{html.escape(bias)}</b>",
        f"🧭 {html.escape(breadth)}  •  {html.escape(regime)}",
        f"✅ <b>{len(rows)} uygun</b>    🔎 {document.get('universe_count') or 0} sembol tarandı",
    ])
    footer = "\n".join([
        "━━━━━━━━━━━━━━━━━━",
        "🚫 <b>En sık elenme nedenleri</b>",
        html.escape(reason_summary(document, reason_limit) or "-"),
        "",
        "ℹ️ Ön değerlendirme: Collector demo",
        "🔍 Canlı takip: Binance public admission",
        "<i>Bu bir Grid V2 tavsiyesidir; otomatik emir açılmaz.</i>",
    ])
    if not rows:
        return [f"{header}\n━━━━━━━━━━━━━━━━━━\nBu döngüde grid için uygun coin yok.\n{footer}"]

    chunks: list[str] = []
    current = header
    for index, candidate in enumerate(rows, 1):
        block = f"\n━━━━━━━━━━━━━━━━━━\n{candidate_block(index, candidate)}"
        if len(current) + len(block) + len(footer) + 1 > max_chars and current != header:
            chunks.append(f"{current}\n━━━━━━━━━━━━━━━━━━\n<i>Liste sonraki mesajda devam ediyor.</i>")
            current = f"📊 <b>GRID V2  •  TAVSİYELER DEVAM</b>\n{block.lstrip()}"
        else:
            current += block
    chunks.append(f"{current}\n{footer}")
    return chunks


def telegram_send(config: dict[str, Any], text: str) -> bool:
    data = urllib.parse.urlencode({
        "chat_id": config["chat_id"],
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }).encode()
    request = urllib.request.Request(f"https://api.telegram.org/bot{config['token']}/sendMessage", data=data)
    with urllib.request.urlopen(request, timeout=20) as response:
        return bool(json.loads(response.read().decode("utf-8")).get("ok"))


def run(dry_run: bool = False, now: float | None = None) -> dict[str, Any]:
    now = now or time.time()
    policy = read_json(POLICY, {})
    document = read_json(CANDIDATES, {})
    if document.get("schema_version") != "grid_candidates_v2" or not document.get("ok"):
        return {"status": "skip", "reason": "candidate_snapshot_not_usable"}
    generated = parse_time(document.get("generated_at"))
    age = None if generated is None else now - generated
    if age is None or age > float(policy.get("candidate_stale_seconds", 2100)):
        return {"status": "skip", "reason": "candidate_snapshot_stale", "age_seconds": None if age is None else round(age, 1)}

    fingerprint = epoch_fingerprint(document)
    state = read_json(STATE, {})
    if state.get("last_epoch_fingerprint") == fingerprint:
        return {"status": "ok_no_update", "generated_at": document.get("generated_at")}

    chunks = build_message_chunks(
        document,
        int(policy.get("max_message_chars", 3800)),
        int(policy.get("reason_summary_limit", 5)),
    )
    result = {
        "generated_at": document.get("generated_at"),
        "eligible_count": len(eligible_candidates(document)),
        "chunk_count": len(chunks),
        "fingerprint": fingerprint,
    }
    if dry_run:
        return {"status": "dry_run", **result, "messages": chunks}

    telegram = read_json(TELEGRAM, {})
    if not telegram.get("token") or not telegram.get("chat_id"):
        return {"status": "error", "reason": "telegram_config_missing", **result}
    for chunk_index, chunk in enumerate(chunks, 1):
        if not telegram_send(telegram, chunk):
            return {"status": "error", "reason": "telegram_send_failed", "failed_chunk": chunk_index, **result}

    write_json_atomic(STATE, {
        "schema_version": "grid_v2_candidate_telegram_state_v1",
        "last_epoch_fingerprint": fingerprint,
        "last_generated_at": document.get("generated_at"),
        "last_sent_at": datetime.fromtimestamp(now, timezone.utc).isoformat(),
        "eligible_count": result["eligible_count"],
        "chunk_count": result["chunk_count"],
    })
    return {"status": "sent", **result}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    result = run(dry_run=args.dry_run)
    print(json.dumps(result, ensure_ascii=False))
    return 1 if result.get("status") == "error" else 0


if __name__ == "__main__":
    raise SystemExit(main())
