from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import math
import pandas as pd

from .models import canonical_sha256


CONTEXT_VERSION = "MarketContextV0.1.0"


@dataclass(frozen=True)
class MarketContextV0:
    schema_version: str
    context_id: str
    context_version: str
    symbol: str
    decision_time: int
    as_of_event_time: int
    trendiness_state: str
    direction_state: str
    volatility_state: str
    trendiness_measure_adx14: float | None
    direction_score_dmi14: float | None
    volatility_percentile_60d: float | None
    valid: bool
    quality_codes: tuple[str, ...]
    provenance: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _finite(value: Any) -> bool:
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def classify_market_context(symbol: str, row: pd.Series) -> MarketContextV0:
    decision_time = int(row["close_time"])
    adx = row.get("indicator.adx.1h.14")
    direction = row.get("context.direction_score.1h.dmi14")
    volatility = row.get("vol.percentile.1h.24.60d")
    required = {
        "ADX_UNAVAILABLE": adx,
        "DIRECTION_UNAVAILABLE": direction,
        "VOLATILITY_PERCENTILE_UNAVAILABLE": volatility,
    }
    quality = [code for code, value in required.items() if not _finite(value)]
    if not bool(row.get("core.valid", False)):
        quality.append("CORE_INVALID")
    if quality:
        payload = {
            "symbol": symbol,
            "decision_time": decision_time,
            "version": CONTEXT_VERSION,
            "valid": False,
            "quality_codes": sorted(set(quality)),
        }
        return MarketContextV0(
            schema_version="MarketContextV0",
            context_id=f"ctx_{canonical_sha256(payload)[:24]}",
            context_version=CONTEXT_VERSION,
            symbol=symbol,
            decision_time=decision_time,
            as_of_event_time=decision_time,
            trendiness_state="UNAVAILABLE",
            direction_state="UNAVAILABLE",
            volatility_state="UNAVAILABLE",
            trendiness_measure_adx14=None,
            direction_score_dmi14=None,
            volatility_percentile_60d=None,
            valid=False,
            quality_codes=tuple(sorted(set(quality))),
            provenance=("FeatureEngineContractV1",),
        )

    adx_value = float(adx)
    direction_value = float(direction)
    volatility_value = float(volatility)
    trendiness_state = "RANGING" if adx_value < 20.0 else "TRANSITION" if adx_value < 25.0 else "TRENDING"
    direction_state = "UP" if direction_value >= 0.20 else "DOWN" if direction_value <= -0.20 else "NEUTRAL"
    if bool(row.get("shock.state", False)):
        volatility_state = "SHOCK"
    elif volatility_value <= 0.20:
        volatility_state = "COMPRESSED"
    elif volatility_value >= 0.80:
        volatility_state = "EXPANDED"
    else:
        volatility_state = "NORMAL"
    payload = {
        "symbol": symbol,
        "decision_time": decision_time,
        "version": CONTEXT_VERSION,
        "trendiness": trendiness_state,
        "direction": direction_state,
        "volatility": volatility_state,
        "adx": adx_value,
        "direction_score": direction_value,
        "volatility_percentile": volatility_value,
    }
    return MarketContextV0(
        schema_version="MarketContextV0",
        context_id=f"ctx_{canonical_sha256(payload)[:24]}",
        context_version=CONTEXT_VERSION,
        symbol=symbol,
        decision_time=decision_time,
        as_of_event_time=decision_time,
        trendiness_state=trendiness_state,
        direction_state=direction_state,
        volatility_state=volatility_state,
        trendiness_measure_adx14=adx_value,
        direction_score_dmi14=direction_value,
        volatility_percentile_60d=volatility_value,
        valid=True,
        quality_codes=("OK",),
        provenance=(
            "indicator.adx.1h.14",
            "context.direction_score.1h.dmi14",
            "vol.percentile.1h.24.60d",
            "shock.state",
        ),
    )
