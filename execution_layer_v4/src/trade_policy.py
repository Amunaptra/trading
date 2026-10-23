from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class PolicyConfig:
    """Aggressive shadow/paper trade policy.

    This layer does not execute orders. It only converts resolved signals into
    trade plans that can be tracked by the shadow tracker.
    """

    profile_name: str = "aggressive_all_engines_v1"

    min_rr1: float = 0.85
    min_rr2: float = 1.45

    # Overheat protection stays active even in aggressive mode.
    scalp_overheat_rsi: float = 78.0
    intraday_overheat_rsi: float = 76.0
    swing_overheat_rsi: float = 74.0
    htf_extreme_rsi: float = 82.0

    max_atr_pct_scalp: float = 1.20
    max_atr_pct_intraday: float = 3.50
    max_atr_pct_swing: float = 9.00

    pullback_entry_enabled: bool = True
    pullback_atr_mult_scalp: float = 0.20
    pullback_atr_mult_intraday: float = 0.25
    pullback_atr_mult_swing: float = 0.35

    # Aggressive RR model, family aware.
    scalp_sl_atr: float = 0.70
    scalp_tp1_atr: float = 0.90
    scalp_tp2_atr: float = 1.80

    intraday_sl_atr: float = 0.70
    intraday_tp1_atr: float = 1.20
    intraday_tp2_atr: float = 2.80

    swing_sl_atr: float = 0.90
    swing_tp1_atr: float = 1.50
    swing_tp2_atr: float = 3.50

    partial_tp1_pct: float = 0.50
    partial_tp2_pct: float = 0.50

    trailing_mode: str = "swing_high_low"
    trailing_swing_lookback_scalp: int = 8
    trailing_swing_lookback_intraday: int = 10
    trailing_swing_lookback_swing: int = 14

    # Freshness / latency guard. These prevent stale collector snapshots from
    # becoming new trade plans. cache_age uses collector cached_at/received_at
    # second timestamps; collector_latency uses Binance/collector latency_ms.
    max_collector_latency_ms: float = 1500.0
    max_cache_age_ms_scalp: float = 2000.0
    max_cache_age_ms_intraday: float = 5000.0
    max_cache_age_ms_swing: float = 15000.0


class TradePolicy:
    """Convert resolved engine signals into risk-managed trade plans.

    Current mode:
    - all engines stay enabled
    - aggressive family-aware TP/SL model
    - TP1 closes 50%, remaining runner moves to break-even
    - trailing intent is swing high/low after TP1
    - high risk plans are kept as shadow-only by the runner output layer
    """

    def __init__(self, config: Optional[PolicyConfig] = None):
        self.config = config or PolicyConfig()

    def build_plans(self, signals: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        # Keep the single best plan per symbol. A real trader should not open
        # multiple concurrent positions on the same coin, even if different
        # engines or directions fire at the same time. ShadowTracker has the
        # final active-position guard; this policy prevents duplicates earlier.
        best_by_symbol: Dict[str, Dict[str, Any]] = {}

        for signal in signals or []:
            plan = self.build_plan(signal)
            if not plan:
                continue

            symbol = str(plan.get("symbol") or "").upper()
            if not symbol:
                continue

            current = best_by_symbol.get(symbol)
            if current is None or self._plan_rank(plan) > self._plan_rank(current):
                best_by_symbol[symbol] = plan

        return list(best_by_symbol.values())

    def build_plan(self, signal: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        symbol = signal.get("symbol")
        side = signal.get("side")
        engine = signal.get("engine") or ""
        timeframe = signal.get("timeframe") or ""
        score = float(signal.get("score") or 0)
        confidence = float(signal.get("confidence") or 0)
        features = signal.get("features") or {}

        raw_entry = self._num(signal.get("entry"))
        raw_stop = self._num(signal.get("stop"))
        raw_tp1 = self._num(signal.get("tp1"))
        raw_tp2 = self._num(signal.get("tp2"))
        raw_rr1 = self._num(signal.get("rr1"))
        raw_rr2 = self._num(signal.get("rr2"))
        atr = self._num(features.get("atr14")) or 0.0
        atr_pct = self._num(features.get("atr_pct")) or 0.0

        blocks: List[str] = []
        reasons: List[str] = []

        if not symbol or side not in {"long", "short"}:
            return None
        if not raw_entry or not raw_stop or not raw_tp1 or not raw_tp2:
            return None
        if raw_rr1 is None or raw_rr2 is None:
            return None
        if not atr or atr <= 0:
            return None

        family = self._family(engine, timeframe)
        reasons.append(f"policy_family_{family}")
        reasons.append(f"policy_profile_{self.config.profile_name}")

        collector_latency_ms, cache_age_ms = self._extract_freshness_metrics(features)
        self._apply_freshness_filter(family, collector_latency_ms, cache_age_ms, blocks, reasons)
        self._apply_overheat_filter(side, family, features, score, blocks, reasons)
        self._apply_volatility_filter(family, atr_pct, blocks, reasons)

        if blocks:
            return None

        planned_entry = self._planned_entry(side, raw_entry, atr, family)
        sl_mult, tp1_mult, tp2_mult = self._family_atr_multipliers(family)
        planned_stop, planned_tp1, planned_tp2 = self._targets_from_atr(
            side=side,
            entry=planned_entry,
            atr=atr,
            sl_mult=sl_mult,
            tp1_mult=tp1_mult,
            tp2_mult=tp2_mult,
        )

        planned_rr1 = self._rr(planned_entry, planned_stop, planned_tp1, side)
        planned_rr2 = self._rr(planned_entry, planned_stop, planned_tp2, side)

        if planned_rr1 is None or planned_rr2 is None:
            return None
        if planned_rr1 < self.config.min_rr1 or planned_rr2 < self.config.min_rr2:
            return None

        position_size_pct = self._position_size_pct(confidence, score, family, atr_pct)
        max_hold_minutes = self._max_hold_minutes(family)
        risk_level = self._risk_level(confidence, score, atr_pct, family)
        is_tradeable = risk_level in {"low", "medium"}
        trailing_lookback = self._trailing_swing_lookback(family)

        if planned_entry != raw_entry:
            reasons.append("pullback_entry_applied")
        reasons.append("aggressive_atr_targets_applied")
        reasons.append("tp1_50pct_then_break_even")
        reasons.append("swing_high_low_trailing_after_tp1")

        return {
            "symbol": symbol,
            "engine": engine,
            "timeframe": timeframe,
            "side": side,
            "state": signal.get("state"),
            "score": score,
            "confidence": confidence,
            "entry": planned_entry,
            "original_entry": raw_entry,
            "stop": planned_stop,
            "original_stop": raw_stop,
            "tp1": planned_tp1,
            "original_tp1": raw_tp1,
            "tp2": planned_tp2,
            "original_tp2": raw_tp2,
            "rr1": planned_rr1,
            "rr2": planned_rr2,
            "original_rr1": raw_rr1,
            "original_rr2": raw_rr2,
            "atr14": atr,
            "atr_pct": atr_pct,
            "collector_latency_ms": collector_latency_ms,
            "cache_age_ms": cache_age_ms,
            "sl_atr_mult": sl_mult,
            "tp1_atr_mult": tp1_mult,
            "tp2_atr_mult": tp2_mult,
            "position_size_pct": position_size_pct,
            "partial_tp1_pct": self.config.partial_tp1_pct,
            "partial_tp2_pct": self.config.partial_tp2_pct,
            "break_even_after_tp1": True,
            "break_even_stop": planned_entry,
            "trailing_enabled": True,
            "trailing_after": "tp1",
            "trailing_mode": self.config.trailing_mode,
            "trailing_swing_lookback": trailing_lookback,
            "trailing_atr_mult": self._trailing_atr_mult(family),
            "max_hold_minutes": max_hold_minutes,
            "risk_level": risk_level,
            "tradeable": is_tradeable,
            "policy_blocks": [],
            "policy_reasons": reasons,
            "source_signal": signal,
        }

    def _extract_freshness_metrics(self, f: Dict[str, Any]) -> tuple[Optional[float], Optional[float]]:
        collector_latency_ms = self._num(f.get("latency_ms"))

        cached_at = self._num(f.get("cached_at") or f.get("received_at"))
        cache_age_ms: Optional[float] = None
        if cached_at:
            # collector cached_at/received_at are Unix seconds.
            cache_age_ms = max(0.0, (time.time() - cached_at) * 1000.0)

        return collector_latency_ms, cache_age_ms

    def _apply_freshness_filter(self, family: str, collector_latency_ms: Optional[float], cache_age_ms: Optional[float], blocks: List[str], reasons: List[str]) -> None:
        if collector_latency_ms is not None:
            if collector_latency_ms > self.config.max_collector_latency_ms:
                blocks.append("collector_latency_too_high")
            else:
                reasons.append("collector_latency_ok")

        max_cache_age = {
            "scalp": self.config.max_cache_age_ms_scalp,
            "intraday": self.config.max_cache_age_ms_intraday,
            "swing": self.config.max_cache_age_ms_swing,
        }.get(family, self.config.max_cache_age_ms_intraday)

        if cache_age_ms is not None:
            if cache_age_ms > max_cache_age:
                blocks.append("cache_age_too_high")
            else:
                reasons.append("cache_age_ok")
        else:
            # Older collector snapshots may not include cached_at. Do not block
            # solely for missing metadata, but keep it visible in reasons.
            reasons.append("cache_age_unavailable")

    def _apply_overheat_filter(self, side: str, family: str, f: Dict[str, Any], score: float, blocks: List[str], reasons: List[str]) -> None:
        rsi = self._num(f.get("rsi14"))
        htf = f.get("bias_1h") or {}
        htf_rsi = self._num(htf.get("rsi14"))
        volume_ratio = self._num(f.get("volume_ratio20")) or 0.0
        breakout_up = bool(f.get("breakout_up20"))
        breakout_down = bool(f.get("breakout_down20"))

        if rsi is None:
            return

        threshold = {
            "scalp": self.config.scalp_overheat_rsi,
            "intraday": self.config.intraday_overheat_rsi,
            "swing": self.config.swing_overheat_rsi,
        }.get(family, 76.0)

        if side == "long" and rsi >= threshold:
            if not (score >= 92 and volume_ratio >= 1.8 and breakout_up):
                blocks.append("long_overheated_rsi")
            else:
                reasons.append("overheat_allowed_by_breakout_volume")

        if side == "short" and rsi <= (100.0 - threshold):
            if not (score >= 92 and volume_ratio >= 1.8 and breakout_down):
                blocks.append("short_oversold_rsi")
            else:
                reasons.append("oversold_short_allowed_by_breakdown_volume")

        if side == "long" and htf_rsi is not None and htf_rsi >= self.config.htf_extreme_rsi and score < 94:
            blocks.append("htf_rsi_extreme")
        if side == "short" and htf_rsi is not None and htf_rsi <= (100.0 - self.config.htf_extreme_rsi) and score < 94:
            blocks.append("htf_rsi_extreme")

    def _apply_volatility_filter(self, family: str, atr_pct: float, blocks: List[str], reasons: List[str]) -> None:
        max_atr = {
            "scalp": self.config.max_atr_pct_scalp,
            "intraday": self.config.max_atr_pct_intraday,
            "swing": self.config.max_atr_pct_swing,
        }.get(family, 3.0)
        if atr_pct and atr_pct > max_atr:
            blocks.append("atr_pct_too_high")
        elif atr_pct:
            reasons.append("atr_pct_acceptable")

    def _planned_entry(self, side: str, entry: float, atr: float, family: str) -> float:
        if not self.config.pullback_entry_enabled or not atr:
            return entry
        mult = {
            "scalp": self.config.pullback_atr_mult_scalp,
            "intraday": self.config.pullback_atr_mult_intraday,
            "swing": self.config.pullback_atr_mult_swing,
        }.get(family, 0.25)
        if side == "long":
            return entry - atr * mult
        return entry + atr * mult

    def _family_atr_multipliers(self, family: str) -> tuple[float, float, float]:
        if family == "scalp":
            return self.config.scalp_sl_atr, self.config.scalp_tp1_atr, self.config.scalp_tp2_atr
        if family == "swing":
            return self.config.swing_sl_atr, self.config.swing_tp1_atr, self.config.swing_tp2_atr
        return self.config.intraday_sl_atr, self.config.intraday_tp1_atr, self.config.intraday_tp2_atr

    def _targets_from_atr(self, side: str, entry: float, atr: float, sl_mult: float, tp1_mult: float, tp2_mult: float) -> tuple[float, float, float]:
        if side == "long":
            return entry - atr * sl_mult, entry + atr * tp1_mult, entry + atr * tp2_mult
        return entry + atr * sl_mult, entry - atr * tp1_mult, entry - atr * tp2_mult

    def _position_size_pct(self, confidence: float, score: float, family: str, atr_pct: float) -> float:
        base = 0.20
        if confidence >= 0.92 and score >= 92:
            base = 0.45
        elif confidence >= 0.84 and score >= 82:
            base = 0.35
        elif confidence >= 0.74 and score >= 72:
            base = 0.25

        if family == "swing":
            base *= 0.75
        elif family == "scalp":
            base *= 0.90

        if atr_pct >= 5:
            base *= 0.65
        elif atr_pct >= 2.5:
            base *= 0.8

        return round(max(0.10, min(0.50, base)), 3)

    def _max_hold_minutes(self, family: str) -> int:
        return {"scalp": 30, "intraday": 180, "swing": 720}.get(family, 120)

    def _trailing_atr_mult(self, family: str) -> float:
        # Kept as fallback for trackers that do not yet support swing high/low trailing.
        return {"scalp": 0.75, "intraday": 1.10, "swing": 1.50}.get(family, 1.0)

    def _trailing_swing_lookback(self, family: str) -> int:
        return {
            "scalp": self.config.trailing_swing_lookback_scalp,
            "intraday": self.config.trailing_swing_lookback_intraday,
            "swing": self.config.trailing_swing_lookback_swing,
        }.get(family, 10)

    def _plan_rank(self, plan: Dict[str, Any]) -> tuple[int, float, float, int]:
        # Higher tuple wins. Prefer tradeable, then lower risk, then higher score/confidence.
        risk = plan.get("risk_level") or "high"
        risk_rank = {"low": 3, "medium": 2, "high": 1}.get(risk, 0)
        tradeable_rank = 1 if plan.get("tradeable") else 0
        score = self._num(plan.get("score")) or 0.0
        confidence = self._num(plan.get("confidence")) or 0.0
        # Small timeframe preference only breaks ties: intraday > swing > scalp.
        family = self._family(str(plan.get("engine") or ""), str(plan.get("timeframe") or ""))
        family_rank = {"intraday": 3, "swing": 2, "scalp": 1}.get(family, 0)
        return tradeable_rank, float(risk_rank), score + confidence, family_rank

    def _risk_level(self, confidence: float, score: float, atr_pct: float, family: str) -> str:
        if confidence >= 0.88 and score >= 85:
            level = "low"
        elif confidence >= 0.75 and score >= 72:
            level = "medium"
        else:
            level = "high"
        if family == "swing" and atr_pct >= 6:
            return "medium" if level == "low" else "high"
        return level

    def _family(self, engine: str, timeframe: str) -> str:
        if "scalp" in engine or timeframe == "5m":
            return "scalp"
        if "swing" in engine or timeframe == "4h":
            return "swing"
        return "intraday"

    def _rr(self, entry: float, stop: float, target: float, side: str) -> Optional[float]:
        risk = entry - stop if side == "long" else stop - entry
        reward = target - entry if side == "long" else entry - target
        if risk <= 0:
            return None
        return reward / risk

    def _num(self, value: Any) -> Optional[float]:
        try:
            if value is None:
                return None
            return float(value)
        except Exception:
            return None
