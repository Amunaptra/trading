#!/usr/bin/env python3
"""Regression coverage for bounded LLM prompt timeframe selection."""

import importlib.util
import os
import unittest
from pathlib import Path


ROOT = Path(os.environ.get("TRADING_ROOT", Path(__file__).resolve().parents[4]))
RUNNER = ROOT / "research_lab/rooms/llm_signal_trader_lab/run_llm_signal_trader_once.py"
SPEC = importlib.util.spec_from_file_location("llm_signal_trader", RUNNER)
LLM = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(LLM)


class PromptCandidateCoverage(unittest.TestCase):
    def test_bounded_prompt_preserves_tradeable_timeframes(self):
        rows = []
        for timeframe in ("15m", "1h", "4h"):
            rows.extend(
                {"symbol": f"{timeframe}_{index}", "timeframe": timeframe, "rank_score": 100 - index}
                for index in range(6)
            )
        config = {
            "timeframes": ["15m", "1h", "4h"],
            "tradeable_timeframes": ["1h", "4h"],
            "llm_prompt_max_candidates": 8,
            "llm_prompt_context_candidates": 2,
        }

        selected = LLM.select_prompt_candidate_rows(rows, config)
        counts = {
            timeframe: sum(1 for row in selected if row["timeframe"] == timeframe)
            for timeframe in config["timeframes"]
        }
        self.assertEqual(counts, {"15m": 2, "1h": 3, "4h": 3})

        compact = LLM.compact_evidence_for_prompt({"candidates": rows}, config)
        roles = [row["prompt_role"] for row in compact["candidates"]]
        self.assertEqual(roles.count("trade_candidate"), 6)
        self.assertEqual(roles.count("context_only"), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
