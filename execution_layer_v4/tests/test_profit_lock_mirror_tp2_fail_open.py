"""Local, no-network test for the tp2 fail-open defect in profit_lock_mirror_once.py.

mirror_row() defaulted a missing/None `tp2` to Decimal("0") and then compared
the live mark price against it directly, so every open long position without
a real tp2 (e.g. every single-target CPC position — lifecycle_reconcile_once.py
writes CPC plans with tp2=None) was reported as tp2_hit=True regardless of
actual profit. If profit_lock_mirror.tp2_capture.enabled is ever turned on,
this causes an unconditional full-quantity MARKET close of every such
position, with no per-engine filtering anywhere in this file.
"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SPEC = importlib.util.spec_from_file_location("profit_lock_mirror_once", ROOT / "profit_lock_mirror_once.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
try:
    SPEC.loader.exec_module(MODULE)
except ModuleNotFoundError:
    MODULE = None


def cpc_single_target_row(mark: str, entry: str, stop: str, tp1: str, side: str = "long", tp2: str | None = None) -> dict:
    """Shape matches lifecycle_reconcile_once.py's cpc_plan_from_artifact()
    output: a single-target CPC plan always carries tp1=<real target>,
    tp2=None (CPC's frozen contract has no second target).
    """
    return {
        "symbol": "BTCUSDT",
        "position": {
            "positionAmt": "1.0" if side == "long" else "-1.0",
            "entryPrice": entry,
            "markPrice": mark,
        },
        "plan_snapshot": {
            "symbol": "BTCUSDT",
            "side": side,
            "stop": stop,
            "tp1": tp1,
            "tp2": tp2,
            "timeframe": "1h",
        },
    }


@unittest.skipIf(MODULE is None, "local working copy omits V4 runtime dependencies")
class Tp2FailOpenDefaultTest(unittest.TestCase):
    def test_missing_tp2_is_not_reported_as_hit_for_a_merely_profitable_long(self):
        # Mark is above entry but has not even reached tp1 -- an ordinary,
        # modestly profitable open position. It must not be confused with a
        # position that reached a (nonexistent) second target.
        row = cpc_single_target_row(mark="40500", entry="40000", stop="38000", tp1="42000")
        result = MODULE.mirror_row(row, settings={})
        self.assertEqual(result["status"], "mirrored")
        self.assertFalse(result["lifecycle"]["tp2_hit_by_mark"])
        self.assertFalse(result["lifecycle"]["tp2_hit"])

    def test_missing_tp2_is_not_reported_as_hit_for_a_profitable_short(self):
        row = cpc_single_target_row(mark="39500", entry="40000", stop="42000", tp1="38000", side="short")
        result = MODULE.mirror_row(row, settings={})
        self.assertEqual(result["status"], "mirrored")
        self.assertFalse(result["lifecycle"]["tp2_hit_by_mark"])
        self.assertFalse(result["lifecycle"]["tp2_hit"])

    def test_a_real_tp2_is_still_reported_as_hit(self):
        # Regression guard: the fix must not disable genuine tp2 detection.
        row = cpc_single_target_row(mark="40500", entry="40000", stop="38000", tp1="42000", tp2="40200")
        result = MODULE.mirror_row(row, settings={})
        self.assertTrue(result["lifecycle"]["tp2_hit_by_mark"])
        self.assertTrue(result["lifecycle"]["tp2_hit"])


if __name__ == "__main__":
    unittest.main()
