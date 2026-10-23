from __future__ import annotations

import json
from typing import Any


def parse_gateway_prepare_output(stdout: str) -> dict[str, Any] | None:
    """Parse the complete prepare command response before log truncation."""
    text = str(stdout or "").strip()
    if not text:
        return None
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None
