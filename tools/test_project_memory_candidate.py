from __future__ import annotations

import importlib.util
from pathlib import Path


candidate = Path("/srv/ai-server/trading/project_memory/scripts/build_project_memory_index.candidate.py")
spec = importlib.util.spec_from_file_location("candidate", candidate)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

expected = {
    "docs/arch/pilot_runtime_v0/ADR-040-protection-post-ack-visibility.md": True,
    "pilot_runtime_v0/runtime/execution_events.jsonl": False,
    "backup/x.md": False,
    "reports/project_memory_x/y.md": False,
}
actual = {path: module.should_index(module.ROOT / path) for path in expected}
print(actual)
if actual != expected:
    raise SystemExit("candidate_path_filter_failed")
