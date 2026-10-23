from __future__ import annotations

from typing import Any


def extract_error_code(payload: Any) -> int | None:
    if isinstance(payload, dict):
        code = payload.get("code")
        try:
            return int(code)
        except Exception:
            return None
    return None


def classify_response(http_status: int | None, payload: Any = None, error_text: str | None = None) -> str:
    code = extract_error_code(payload)
    text = (error_text or "")
    if isinstance(payload, dict):
        text += " " + str(payload.get("msg") or "")

    text_l = text.lower()

    if http_status is not None and 200 <= int(http_status) < 300:
        return "SUCCESS"

    if http_status == 418:
        return "IP_BAN"
    if http_status == 429:
        return "RATE_LIMIT"
    if http_status == 408 or code == -1007 or "timeout waiting" in text_l:
        return "BACKEND_TIMEOUT"
    if code == -1109 or "invalid account" in text_l:
        return "INVALID_ACCOUNT"
    if code == -1121 or "invalid symbol" in text_l:
        return "INVALID_SYMBOL"
    if code == -1021 or "timestamp" in text_l:
        return "TIMESTAMP_RECVWINDOW"
    if code == -1022 or "signature" in text_l:
        return "SIGNATURE_ERROR"
    if code == -2015:
        return "API_KEY_PERMISSION"
    if http_status is not None and 400 <= int(http_status) < 500:
        return "CLIENT_ERROR"
    if http_status is not None and int(http_status) >= 500:
        return "SERVER_ERROR"
    return "UNKNOWN"
