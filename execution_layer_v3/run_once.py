#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

from src.executor import run_cycle


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    state = run_cycle(root)
    print(json.dumps(state["summary"], indent=2, sort_keys=True))
