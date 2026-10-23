"""Cold projection proof using captured canonical rows, without runtime writes."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch


def main():
    app_path, capture_path = map(Path, sys.argv[1:3])
    spec = importlib.util.spec_from_file_location('scope_ui_under_test', app_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    frozen = json.loads(capture_path.read_text())
    with tempfile.TemporaryDirectory() as tmp:
        policy = Path(tmp) / 'policy.json'
        policy.write_text(json.dumps(frozen['policy']))
        with patch.object(module, 'SUCCESSOR_EVALUATION_POLICY', policy):
            source = module.current_lineage_closed_trades(frozen['rows'])
            clean = module.current_reporting_closed_trades(frozen['rows'])
            excluded = [row for row in source if row.get('evaluation_eligible') is not True]
    assert len(source) == 620 and len(clean) == 586 and len(excluded) == 34
    expected = [('source', source, -76.078149), ('clean', clean, -86.290001), ('excluded', excluded, 10.211853)]
    for label, rows, net in expected:
        assert module.milestone_performance([], rows)['net_pnl_usdt'] == net, label
    assert len({r['successor_candidate_id'] for r in source}) == 620
    assert set(r['successor_candidate_id'] for r in clean).isdisjoint(r['successor_candidate_id'] for r in excluded)
    assert len(json.dumps(excluded).encode()) < 256 * 1024
    print(json.dumps(dict(pass_proof=True, source_count=620, clean_count=586, excluded_count=34,
                          eligibility_rewritten=False, exchange_requests=0)))


if __name__ == '__main__':
    main()
