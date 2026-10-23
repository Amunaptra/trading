"""Synthetic contract parity, not a historical performance replay."""
import random
import unittest
import ast
from pathlib import Path

import pandas as pd
import numpy as np

from research_lab.alpha_program_v1.cpc_demo_decision import RANK_FEATURES, decide
from research_lab.alpha_program_v1.tests.test_cpc_demo_decision import TIME, fixture, eligible

# Compile the actual two pure functions without importing the offline dataset
# loader (which requires pyarrow). This is function parity, not harness parity.
source = Path(__file__).resolve().parents[2] / 'validation_harness/generic_runner/strategies/coordinated_participation_plugin.py'
tree = ast.parse(source.read_text(encoding='utf-8'))
nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef)
         and node.name in {'_source_continuity', '_eligible_panel'}]
assert len(nodes) == 2
namespace = {'pd': pd, 'np': np}
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), 'exec'), namespace)
_eligible_panel = namespace['_eligible_panel']


class FrozenParityTests(unittest.TestCase):
    def test_seeded_precomputed_panels_match_frozen_selection(self):
        rng = random.Random(811)
        for trial in range(40):
            snapshot = fixture()
            for row in snapshot['rows']:
                for name in RANK_FEATURES:
                    row[name + '_rank'] = rng.uniform(-1, 1)
                row['oi_change_6h'] = rng.uniform(-0.1, 0.1)
                row['funding_z30'] = rng.uniform(-3, 3)
            if trial % 2:
                row = eligible(snapshot['rows'][trial % 50], 0.9)
                row['oi_change_6h'], row['funding_z30'] = 0.1, 0.0
            expected = _eligible_panel(pd.DataFrame(snapshot['rows'])).sort_values(
                ['selector_score', 'symbol'], ascending=[False, True])
            actual = decide(snapshot, decision_time=TIME, last_selected={})
            if expected.empty:
                self.assertEqual(actual['status'], 'NO_CANDIDATE')
            else:
                self.assertEqual(actual['status'], 'CANDIDATE')
                self.assertEqual(actual['candidate']['symbol'], expected.iloc[0]['symbol'])
                self.assertAlmostEqual(actual['candidate']['selector_score'], expected.iloc[0]['selector_score'])


if __name__ == '__main__':
    unittest.main()
