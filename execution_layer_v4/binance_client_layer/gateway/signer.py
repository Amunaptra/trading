from __future__ import annotations

import hashlib
import hmac
import time
import urllib.parse
from dataclasses import dataclass


@dataclass(frozen=True)
class BinanceCredentials:
    api_key: str
    api_secret: str
    recv_window: str = "60000"


def sign_params(params: dict, secret: str) -> tuple[str, str]:
    qs = urllib.parse.urlencode(params)
    sig = hmac.new(secret.encode(), qs.encode(), hashlib.sha256).hexdigest()
    return qs, sig


def timestamp_ms() -> int:
    return int(time.time() * 1000)
