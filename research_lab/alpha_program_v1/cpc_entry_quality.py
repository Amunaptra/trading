"""Pure CPC directional and continuation-entry quality gates.

No exchange access, reservation, persistence, or order write is performed here.
The runtime supplies the immutable hourly snapshot and already-closed 5m bars.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from typing import Any


SCHEMA_VERSION = "CPCEntryQualityPolicyV1"
STOP_ATR_MULTIPLE = Decimal("1.25")


def _number(value: Any) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("boolean_is_not_numeric")
    try:
        number = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError("invalid_number") from None
    if not number.is_finite():
        raise ValueError("nonfinite_number")
    return number


def _row(snapshot: Mapping[str, Any], symbol: str) -> Mapping[str, Any]:
    rows = snapshot.get("rows")
    if not isinstance(rows, list):
        raise ValueError("snapshot_rows_invalid")
    matches = [row for row in rows
               if isinstance(row, Mapping) and row.get("symbol") == symbol]
    if len(matches) != 1:
        raise ValueError("candidate_snapshot_row_not_unique")
    return matches[0]


def evaluate_directional_alignment(
    *, candidate: Mapping[str, Any], snapshot: Mapping[str, Any],
    policy: Mapping[str, Any],
) -> dict[str, Any]:
    """Reject relative-weakness Shorts that are not absolute bearish continuation."""
    try:
        if policy.get("schema_version") != SCHEMA_VERSION:
            raise ValueError("entry_quality_policy_schema_invalid")
        if policy.get("approval_status") != "APPROVED" or policy.get("enabled") is not True:
            raise ValueError("entry_quality_policy_not_approved")
        symbol = str(candidate.get("symbol") or "").upper()
        side = str(candidate.get("side") or "").lower()
        if not symbol or side not in {"long", "short"}:
            raise ValueError("candidate_identity_invalid")
        row = _row(snapshot, symbol)
        if side == "long":
            return {"status": "PASSED", "gate": "directional_alignment",
                    "symbol": symbol, "side": side, "reasons": [],
                    "metrics": {"mode": "short_only_v1"}}

        return_4 = _number(row.get("return_4"))
        return_12 = _number(row.get("return_12"))
        momentum = _number(row.get("multi_horizon_momentum"))
        btc_return_12 = return_12 - _number(row.get("relative_btc_12"))
        universe_return_12 = return_12 - _number(row.get("relative_universe_12"))
        metrics = {
            "return_4": str(return_4), "return_12": str(return_12),
            "multi_horizon_momentum": str(momentum),
            "implied_btc_return_12": str(btc_return_12),
            "implied_universe_return_12": str(universe_return_12),
        }
        reasons = []
        if return_4 >= 0:
            reasons.append("short_return_4_not_negative")
        if return_12 >= 0:
            reasons.append("short_return_12_not_negative")
        if momentum >= 0:
            reasons.append("short_absolute_momentum_not_negative")
        if btc_return_12 > 0:
            reasons.append("short_btc_regime_not_bearish")
        if universe_return_12 > 0:
            reasons.append("short_universe_regime_not_bearish")
        return {"status": "REJECTED" if reasons else "PASSED",
                "gate": "directional_alignment", "symbol": symbol,
                "side": side, "reasons": reasons, "metrics": metrics}
    except (ValueError, TypeError, KeyError) as exc:
        return {"status": "UNAVAILABLE", "gate": "directional_alignment",
                "symbol": candidate.get("symbol"), "side": candidate.get("side"),
                "reasons": [str(exc)], "metrics": {}}


def evaluate_continuation_entry(
    *, candidate: Mapping[str, Any], snapshot: Mapping[str, Any],
    closed_5m_bars: Sequence[Mapping[str, Any]], quote: Mapping[str, Any],
    policy: Mapping[str, Any], now_ms: int,
) -> dict[str, Any]:
    """Choose either an early continuation or a closed-5m retest/resume route."""
    try:
        if policy.get("schema_version") != SCHEMA_VERSION:
            raise ValueError("entry_quality_policy_schema_invalid")
        entry_policy = policy.get("continuation_entry")
        if not isinstance(entry_policy, Mapping) or entry_policy.get("enabled") is not True:
            raise ValueError("continuation_entry_policy_not_enabled")
        if entry_policy.get("confirmation_timeframe") != "5m":
            raise ValueError("confirmation_timeframe_invalid")
        symbol = str(candidate.get("symbol") or "").upper()
        side = str(candidate.get("side") or "").lower()
        decision_time = candidate.get("decision_time")
        if not symbol or side not in {"long", "short"} or type(decision_time) is not int:
            raise ValueError("candidate_identity_invalid")
        if type(now_ms) is not int or now_ms <= decision_time:
            raise ValueError("evaluation_time_invalid")
        row = _row(snapshot, symbol)
        reference = _number(row.get("close"))
        atr = _number(row.get("atr14"))
        if reference <= 0 or atr <= 0:
            raise ValueError("signal_geometry_invalid")
        early_fraction = _number(entry_policy.get("max_early_extension_r"))
        resume_fraction = _number(entry_policy.get("max_resume_extension_r"))
        invalidation_r = _number(entry_policy.get("original_invalidation_r"))
        if early_fraction <= 0 or resume_fraction <= 0 or invalidation_r != 1:
            raise ValueError("entry_route_r_limits_invalid")
        one_r = STOP_ATR_MULTIPLE * atr
        early_extension = one_r * early_fraction
        resume_extension = one_r * resume_fraction
        invalidation = (reference - one_r if side == "long"
                        else reference + one_r)
        touch = _number(quote.get("best_ask") if side == "long" else quote.get("best_bid"))
        directional_touch = ((touch - reference) if side == "long"
                             else (reference - touch))
        invalidated_now = touch <= invalidation if side == "long" else touch >= invalidation
        leg_guard = entry_policy.get("pre_signal_leg_guard")
        extended_leg = False
        deep_retest_distance = Decimal("0")
        leg_metrics = None
        if isinstance(leg_guard, Mapping) and leg_guard.get("enabled") is True:
            if leg_guard.get("lookback_bars") != 4:
                raise ValueError("pre_signal_leg_lookback_invalid")
            min_extension_r = _number(leg_guard.get("min_directional_extension_r"))
            min_retrace_r = _number(leg_guard.get("min_retrace_r"))
            if min_extension_r <= 0 or not Decimal("0") < min_retrace_r < Decimal("1"):
                raise ValueError("pre_signal_leg_policy_invalid")
            return_4 = _number(row.get("return_4"))
            prior_close = reference / return_4.exp()
            directional_leg = ((reference - prior_close) if side == "long"
                               else (prior_close - reference))
            leg_extension_r = directional_leg / one_r
            extended_leg = leg_extension_r >= min_extension_r
            deep_retest_distance = one_r * min_retrace_r
            leg_metrics = {
                "lookback_bars": 4,
                "return_4": str(return_4),
                "prior_close": str(prior_close),
                "directional_leg": str(directional_leg),
                "leg_extension_r": str(leg_extension_r),
                "min_directional_extension_r": str(min_extension_r),
                "required_retrace_r": str(min_retrace_r),
            }
        mature_guard = entry_policy.get("long_mature_impulse_guard")
        mature_long = False
        extreme_long = False
        mature_metrics = None
        if (side == "long" and isinstance(mature_guard, Mapping)
                and mature_guard.get("enabled") is True):
            rsi = _number(row.get("rsi14"))
            extension = _number(row.get("ema20_atr_extension"))
            acceleration = _number(row.get("momentum_acceleration_1h_vs_prior3"))
            trend_age = _number(row.get("trend_age_up"))
            min_rsi = _number(mature_guard.get("min_rsi14"))
            min_extension = _number(mature_guard.get("min_ema20_atr_extension"))
            max_acceleration = _number(mature_guard.get("max_momentum_acceleration"))
            min_trend_age = _number(mature_guard.get("min_trend_age"))
            extreme_min_rsi = _number(mature_guard.get("extreme_min_rsi14"))
            extreme_min_extension = _number(
                mature_guard.get("extreme_min_ema20_atr_extension"))
            if not (0 < min_rsi < 100 and min_extension > 0
                    and max_acceleration is not None and min_trend_age >= 1
                    and min_rsi <= extreme_min_rsi < 100
                    and extreme_min_extension >= min_extension):
                raise ValueError("long_mature_impulse_policy_invalid")
            extreme_long = (rsi >= extreme_min_rsi
                            and extension >= extreme_min_extension)
            mature_long = (rsi >= min_rsi and extension >= min_extension
                           and (acceleration <= max_acceleration
                                or trend_age >= min_trend_age
                                or extreme_long))
            mature_metrics = {
                "rsi14": str(rsi),
                "ema20_atr_extension": str(extension),
                "momentum_acceleration_1h_vs_prior3": str(acceleration),
                "trend_age_up": str(trend_age),
                "parabolic_extreme": extreme_long,
            }
        weak_close_guard = entry_policy.get("long_weak_close_guard")
        weak_close_long = False
        weak_close_metrics = None
        if (side == "long" and isinstance(weak_close_guard, Mapping)
                and weak_close_guard.get("enabled") is True):
            close_location = _number(row.get("decision_candle_close_location"))
            return_4 = _number(row.get("return_4"))
            acceleration = _number(row.get("momentum_acceleration_1h_vs_prior3"))
            min_close_location = _number(
                weak_close_guard.get("min_directional_close_location"))
            max_return_4 = _number(weak_close_guard.get("max_return_4"))
            max_acceleration = _number(
                weak_close_guard.get("max_momentum_acceleration"))
            if (not Decimal("0") < min_close_location < Decimal("1")
                    or max_return_4 > 0 or max_acceleration > 0
                    or not Decimal("0") <= close_location <= Decimal("1")):
                raise ValueError("long_weak_close_policy_invalid")
            weak_close_long = (
                close_location < min_close_location
                and (return_4 <= max_return_4 or acceleration <= max_acceleration)
            )
            weak_close_metrics = {
                "directional_close_location": str(close_location),
                "return_4": str(return_4),
                "momentum_acceleration_1h_vs_prior3": str(acceleration),
            }
        impulse_guard = entry_policy.get("decision_impulse_guard")
        impulse_requires_retest = False
        impulse_metrics = None
        if isinstance(impulse_guard, Mapping) and impulse_guard.get("enabled") is True:
            pre_atr = _number(row.get("pre_decision_atr14"))
            candle_open = _number(row.get("decision_candle_open"))
            candle_high = _number(row.get("decision_candle_high"))
            candle_low = _number(row.get("decision_candle_low"))
            close_location = _number(row.get("decision_candle_close_location"))
            min_body = _number(impulse_guard.get("min_directional_body_pre_atr"))
            min_range = _number(impulse_guard.get("min_range_pre_atr"))
            min_close_location = _number(
                impulse_guard.get("min_directional_close_location"))
            if (pre_atr <= 0 or candle_low > min(candle_open, reference)
                    or candle_high < max(candle_open, reference)
                    or candle_high <= candle_low
                    or not Decimal("0") <= close_location <= Decimal("1")
                    or min_body <= 0 or min_range <= 0
                    or not Decimal("0") < min_close_location <= Decimal("1")):
                raise ValueError("decision_impulse_geometry_invalid")
            directional_body = ((reference - candle_open) if side == "long"
                                else (candle_open - reference))
            directional_close_location = (close_location if side == "long"
                                          else Decimal("1") - close_location)
            body_pre_atr = directional_body / pre_atr
            range_pre_atr = (candle_high - candle_low) / pre_atr
            impulse_requires_retest = (
                body_pre_atr >= min_body
                and range_pre_atr >= min_range
                and directional_close_location >= min_close_location
            )
            impulse_metrics = {
                "pre_decision_atr14": str(pre_atr),
                "directional_body_pre_atr": str(body_pre_atr),
                "range_pre_atr": str(range_pre_atr),
                "directional_close_location": str(directional_close_location),
            }
        if invalidated_now:
            return {"status": "REJECTED_INVALIDATED", "gate": "continuation_entry",
                    "route": None, "symbol": symbol, "side": side,
                    "reason": "original_signal_invalidation_crossed",
                    "signal_reference": str(reference),
                    "original_invalidation": str(invalidation),
                    "execution_touch": str(touch)}
        bars = []
        for raw in closed_5m_bars:
            if not isinstance(raw, Mapping) or raw.get("closed") is not True:
                continue
            if str(raw.get("symbol") or "").upper() != symbol:
                continue
            if raw.get("timeframe") != "5m":
                continue
            close_time = raw.get("close_time")
            if type(close_time) is not int or not decision_time < close_time <= now_ms:
                continue
            bars.append({"close_time": close_time,
                         "high": _number(raw.get("high")),
                         "low": _number(raw.get("low")),
                         "close": _number(raw.get("close"))})
        bars.sort(key=lambda item: item["close_time"])
        if len({item["close_time"] for item in bars}) != len(bars):
            raise ValueError("duplicate_confirmation_bars")

        for bar in bars:
            if ((side == "long" and bar["low"] <= invalidation)
                    or (side == "short" and bar["high"] >= invalidation)):
                return {"status": "REJECTED_INVALIDATED",
                        "gate": "continuation_entry", "route": None,
                        "symbol": symbol, "side": side,
                        "reason": "original_signal_invalidation_crossed",
                        "signal_reference": str(reference),
                        "original_invalidation": str(invalidation),
                        "invalidation_bar_close_time": bar["close_time"]}

        # EARLY_CONTINUATION exists only before the first completed 5m bar.
        # Once that structural boundary is crossed, a later pullback near the
        # signal must not be mislabeled as an early entry; it needs resume proof.
        if not bars and directional_touch <= early_extension:
            if extended_leg:
                return {"status": "WATCHING_RETEST", "gate": "continuation_entry",
                        "route": "RETEST_RESUME", "symbol": symbol, "side": side,
                        "reason": "pre_signal_leg_extended_requires_deep_retest",
                        "signal_reference": str(reference),
                        "original_invalidation": str(invalidation),
                        "execution_touch": str(touch),
                        "signal_extension_r": str(directional_touch / one_r),
                        "pre_signal_leg_metrics": leg_metrics,
                        "observed_bars": len(bars)}
            if impulse_requires_retest:
                return {"status": "WATCHING_RETEST", "gate": "continuation_entry",
                        "route": "RETEST_RESUME", "symbol": symbol, "side": side,
                        "reason": "decision_candle_impulse_requires_retest",
                        "signal_reference": str(reference),
                        "original_invalidation": str(invalidation),
                        "execution_touch": str(touch),
                        "signal_extension_r": str(directional_touch / one_r),
                        "decision_impulse_metrics": impulse_metrics,
                        "observed_bars": len(bars)}
            if mature_long:
                return {"status": "WATCHING_RETEST", "gate": "continuation_entry",
                        "route": "RETEST_RESUME", "symbol": symbol, "side": side,
                        "reason": ("long_parabolic_extreme_requires_retest"
                                   if extreme_long else
                                   "long_mature_impulse_requires_retest"),
                        "signal_reference": str(reference),
                        "original_invalidation": str(invalidation),
                        "execution_touch": str(touch),
                        "signal_extension_r": str(directional_touch / one_r),
                        "mature_impulse_metrics": mature_metrics,
                        "observed_bars": len(bars)}
            if weak_close_long:
                return {"status": "WATCHING_RETEST", "gate": "continuation_entry",
                        "route": "RETEST_RESUME", "symbol": symbol, "side": side,
                        "reason": "long_weak_close_requires_retest",
                        "signal_reference": str(reference),
                        "original_invalidation": str(invalidation),
                        "execution_touch": str(touch),
                        "signal_extension_r": str(directional_touch / one_r),
                        "weak_close_metrics": weak_close_metrics,
                        "observed_bars": len(bars)}
            return {"status": "READY", "gate": "continuation_entry",
                    "route": "EARLY_CONTINUATION", "symbol": symbol, "side": side,
                    "signal_reference": str(reference),
                    "original_invalidation": str(invalidation),
                    "execution_touch": str(touch),
                    "signal_extension_r": str(directional_touch / one_r),
                    "observed_bars": len(bars)}

        retest_index = None
        for index, bar in enumerate(bars):
            if extended_leg:
                retest_level = (reference - deep_retest_distance if side == "long"
                                else reference + deep_retest_distance)
                retest = ((bar["low"] <= retest_level and bar["close"] > retest_level)
                          if side == "long"
                          else (bar["high"] >= retest_level and bar["close"] < retest_level))
            else:
                retest_level = reference
                retest = ((bar["low"] <= reference and bar["close"] > reference)
                          if side == "long"
                          else (bar["high"] >= reference and bar["close"] < reference))
            if retest:
                retest_index = index
                break
        if retest_index is None:
            result = {"status": "WATCHING_RETEST", "gate": "continuation_entry",
                    "route": "RETEST_RESUME", "symbol": symbol, "side": side,
                    "signal_reference": str(reference),
                    "signal_extension_r": str(directional_touch / one_r),
                    "observed_bars": len(bars)}
            if extended_leg:
                result.update(
                    reason="pre_signal_leg_extended_waiting_deep_retest",
                    required_retest_level=str(reference - deep_retest_distance
                                              if side == "long"
                                              else reference + deep_retest_distance),
                    pre_signal_leg_metrics=leg_metrics,
                )
            return result

        retest_bar = bars[retest_index]
        resume = None
        for bar in bars[retest_index + 1:]:
            if ((side == "long" and bar["close"] > retest_bar["high"])
                    or (side == "short" and bar["close"] < retest_bar["low"])):
                resume = bar
                break
        if resume is None:
            return {"status": "WATCHING_RESUME", "gate": "continuation_entry",
                    "route": "RETEST_RESUME", "symbol": symbol, "side": side,
                    "signal_reference": str(reference),
                    "retest_close_time": retest_bar["close_time"],
                    "observed_bars": len(bars)}

        resume_level = retest_bar["high"] if side == "long" else retest_bar["low"]
        post_resume_extension = ((touch - resume_level) if side == "long"
                                 else (resume_level - touch))
        # A historical closed bar proving the resume is not sufficient if the
        # executable touch has already fallen back through that breakout.
        # The old one-sided chase check accepted negative extension, which
        # means exactly that failure state (long below / short above the
        # resume level). Keep the candidate alive, but require a fresh holding
        # touch before granting execution authority.
        if post_resume_extension < 0:
            return {"status": "WATCHING_RESUME", "gate": "continuation_entry",
                    "route": "RETEST_RESUME", "symbol": symbol, "side": side,
                    "reason": "resume_breakout_not_holding_at_execution_touch",
                    "signal_reference": str(reference),
                    "resume_level": str(resume_level),
                    "execution_touch": str(touch),
                    "resume_extension_r": str(post_resume_extension / one_r),
                    "retest_close_time": retest_bar["close_time"],
                    "resume_close_time": resume["close_time"],
                    "observed_bars": len(bars)}
        if post_resume_extension > resume_extension:
            return {"status": "REJECTED_MISSED_MOVE", "gate": "continuation_entry",
                    "route": "RETEST_RESUME", "symbol": symbol, "side": side,
                    "reason": "resume_execution_touch_extension_exceeded",
                    "signal_reference": str(reference),
                    "resume_level": str(resume_level),
                    "max_extension": str(resume_extension),
                    "observed_extension": str(post_resume_extension),
                    "retest_close_time": retest_bar["close_time"],
                    "resume_close_time": resume["close_time"]}
        result = {"status": "READY", "gate": "continuation_entry",
                "route": "RETEST_RESUME", "symbol": symbol, "side": side,
                "signal_reference": str(reference),
                "resume_level": str(resume_level),
                "retest_close_time": retest_bar["close_time"],
                "resume_close_time": resume["close_time"],
                "execution_touch": str(touch),
                "signal_extension_r": str(directional_touch / one_r),
                "resume_extension_r": str(post_resume_extension / one_r),
                "observed_bars": len(bars)}
        if extended_leg:
            result["pre_signal_leg_metrics"] = leg_metrics
        return result
    except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
        return {"status": "UNAVAILABLE", "gate": "continuation_entry",
                "symbol": candidate.get("symbol"), "side": candidate.get("side"),
                "reason": str(exc)}
