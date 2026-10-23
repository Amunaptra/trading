"""Display-only marker separating closed trades before/after the Faz1+2
risk-stabilization go-live. Never filters or hides rows - labels only.
"""
import importlib.util
from pathlib import Path

from execution_layer_v4.ui.app import tag_post_risk_stabilization

PATH = Path(__file__).resolve().parents[1] / 'ui' / 'app.py'
SPEC = importlib.util.spec_from_file_location('post_risk_stabilization_tag_app', PATH)
APP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(APP)


def test_row_closed_after_cutoff_is_tagged_true():
    rows = tag_post_risk_stabilization([{"closed_at": "2026-10-21T12:00:00+00:00"}])
    assert rows[0]["post_risk_stabilization"] is True


def test_row_closed_before_cutoff_is_tagged_false():
    rows = tag_post_risk_stabilization([{"closed_at": "2026-10-20T12:00:00+00:00"}])
    assert rows[0]["post_risk_stabilization"] is False


def test_row_with_no_timestamp_is_tagged_false_not_dropped():
    rows = tag_post_risk_stabilization([{"symbol": "BTCUSDT"}])
    assert len(rows) == 1
    assert rows[0]["post_risk_stabilization"] is False


def test_prefers_binance_closed_at_over_closed_at():
    rows = tag_post_risk_stabilization([{
        "binance_closed_at": "2026-10-21T12:00:00+00:00",
        "closed_at": "2026-10-20T12:00:00+00:00",
    }])
    assert rows[0]["post_risk_stabilization"] is True


def test_never_removes_or_reorders_rows():
    original = [{"closed_at": "2026-10-20T12:00:00+00:00"}, {"closed_at": "2026-10-21T12:00:00+00:00"}]
    rows = tag_post_risk_stabilization(list(original))
    assert len(rows) == 2
    assert rows[0]["closed_at"] == original[0]["closed_at"]
    assert rows[1]["closed_at"] == original[1]["closed_at"]


def test_tag_survives_the_paged_api_allowlist_projection():
    row = dict(id='1', symbol='BTCUSDT', engine='cpc', side='long', outcome='tp1',
               net_pnl_usdt='1', evaluation_eligible=True, net_pnl_basis='EXCLUDING_FUNDING',
               funding_data_status='NOT_RECONCILED', operator_intervention=None,
               funding_reconciliation=None, post_risk_stabilization=True)
    snapshot = dict(updated_at='2026-10-21T12:00:00Z', closed_trades=[row], closed_trades_all=[row],
                    closed_trades_evaluation_excluded=[], milestone_closed_trades=[row])
    page = APP.closed_page_payload(snapshot, {'scope': 'current'})
    assert page['rows'][0]['post_risk_stabilization'] is True
