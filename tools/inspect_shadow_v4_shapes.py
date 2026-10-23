from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path("/srv/ai-server/trading")


def walk_examples(value: Any, path: str = "root", out: list[tuple[str, dict[str, Any]]] | None = None) -> list[tuple[str, dict[str, Any]]]:
    if out is None:
        out = []
    if len(out) >= 10:
        return out
    if isinstance(value, dict):
        keys = set(value)
        if keys & {"symbol", "coin", "engine", "side", "status", "entry", "opened_at"}:
            out.append((path, {k: value.get(k) for k in list(value)[:40]}))
            return out
        for key, child in list(value.items())[:200]:
            walk_examples(child, f"{path}.{key}", out)
            if len(out) >= 10:
                break
    elif isinstance(value, list):
        for idx, child in enumerate(value[:50]):
            walk_examples(child, f"{path}[{idx}]", out)
            if len(out) >= 10:
                break
    return out


def main() -> int:
    for rel in [
        "signal_layer/runtime/shadow_positions.json",
        "signal_layer/runtime/shadow_summary.json",
        "signal_layer/runtime/tradeable_plans.json",
        "execution_layer_v4/runtime/execution_candidates.json",
        "execution_layer_v4/runtime/entry_submit_result.json",
    ]:
        path = ROOT / rel
        print("\n###", rel, path.exists(), path.stat().st_size if path.exists() else None)
        if not path.exists():
            continue
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        print("type", type(payload).__name__)
        if isinstance(payload, dict):
            print("keys", list(payload)[:100])
            for key, value in list(payload.items())[:25]:
                print(" item", key, type(value).__name__, len(value) if hasattr(value, "__len__") else "-")
                if isinstance(value, list) and value and isinstance(value[0], dict):
                    print("  first_list_keys", list(value[0])[:80])
                if isinstance(value, dict):
                    print("  subkeys", list(value)[:50])
        elif isinstance(payload, list):
            print("len", len(payload))
            if payload and isinstance(payload[0], dict):
                print("first_keys", list(payload[0])[:100])
        for ex_path, obj in walk_examples(payload):
            print(" example", ex_path, json.dumps(obj, ensure_ascii=False)[:1200])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
