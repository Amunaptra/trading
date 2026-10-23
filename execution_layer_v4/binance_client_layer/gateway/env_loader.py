from __future__ import annotations

from pathlib import Path


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()
    return env


def load_v4_binance_env(root: Path) -> dict[str, str]:
    return load_env(root / "secrets" / "binance_futures_trade.env")
