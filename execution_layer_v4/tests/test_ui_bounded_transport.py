"""Transport separation preserves ledger truth and full accounting aggregates."""
import copy
import gzip
import importlib.util
import json
from pathlib import Path
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / 'ui' / 'app.py'
SPEC = importlib.util.spec_from_file_location('bounded_transport_app', PATH)
APP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(APP)


def snapshot():
    rows = [dict(id=str(i),symbol=f'COIN{i}USDT',engine='cpc',side='short' if i%2 else 'long',
                 outcome='stop' if i%2 else 'tp1',net_pnl_usdt=str(i),
                 evaluation_eligible=True,net_pnl_basis='EXCLUDING_FUNDING',
                 funding_data_status='NOT_RECONCILED',operator_intervention=None,
                 funding_reconciliation={'asof_ms':123,'net_including_funding_asof_usdt':'1.2'})
            for i in range(120)]
    return dict(updated_at='2026-10-18T15:00:00Z',positions=[{'symbol':'OPENUSDT'}],
                open_orders=[{'order_id':42}],pnl={'net_pnl_usdt':'-83.1111'},
                counts={'closed':120},closed_evaluation_scopes={'excluded_reasons':{'INCIDENT':1}},
                closed_trades=rows,closed_trades_all=rows,closed_trades_evaluation_excluded=rows[:2],
                milestone_closed_trades=rows,db_read_model={'closed_trades':rows,'parity':{'ok':True}})


def test_live_omits_duplicate_history_not_risk_or_aggregate_truth():
    original=snapshot();before=copy.deepcopy(original)
    out=APP.live_snapshot_payload(original)
    assert original==before
    assert all(name not in out for name in ('closed_trades','closed_trades_all','closed_trades_evaluation_excluded','milestone_closed_trades'))
    assert 'closed_trades' not in out['db_read_model']
    for key in ('positions','open_orders','pnl','counts','closed_evaluation_scopes'):
        assert out[key]==original[key]
    assert out['latest_closed_trade']==original['closed_trades'][0]
    assert len(json.dumps(out)) < len(json.dumps(original)) / 10


def test_page_filters_before_offset_and_preserves_cash_incident_and_funding():
    original=snapshot();before=copy.deepcopy(original)
    page=APP.closed_page_payload(original,{'scope':'current','side':'short','offset':'50','limit':'10'})
    assert page['total']==60 and [r['id'] for r in page['rows']]==[str(i) for i in range(101,120,2)]
    assert page['has_more'] is False and original==before
    assert page['rows'][0]['net_pnl_usdt']=='101'
    assert page['rows'][0]['funding_data_status']=='NOT_RECONCILED'
    assert page['rows'][0]['funding_reconciliation']==original['closed_trades'][101]['funding_reconciliation']
    assert page['bounded_window'] and page['accounting_unchanged']


def test_invalid_page_rejected():
    for args in [{'scope':'bad'},{'limit':'51'},{'limit':'0'},{'offset':'-1'},{'offset':'5001'},{'limit':'bad'}]:
        try:
            APP.closed_page_payload(snapshot(),args)
        except ValueError:
            continue
        raise AssertionError(('invalid_page_accepted',args))


def test_page_scopes_do_not_merge_incidents_into_clean_sample():
    s=snapshot();s['closed_trades_evaluation_excluded']=[dict(s['closed_trades'][0],evaluation_eligible=False,evaluation_reason='EXECUTION_INCIDENT')]
    assert APP.closed_page_payload(s,{'scope':'current_excluded'})['rows'][0]['evaluation_eligible'] is False
    assert len(APP.closed_page_payload(s,{'scope':'all'})['rows'])==50
    assert APP.closed_page_payload(s,{'q':'COIN119'})['rows'][0]['symbol']=='COIN119USDT'


def test_routes_legacy_gzip_live_and_page_round_trip():
    client=APP.app.test_client();s=snapshot()
    with patch.object(APP,'build_snapshot',return_value=s):
        legacy=client.get('/api/snapshot')
        assert legacy.get_json()==s
        compressed=client.get('/api/snapshot',headers={'Accept-Encoding':'gzip'})
        assert compressed.headers['Content-Encoding']=='gzip'
        assert int(compressed.headers['Content-Length'])==len(compressed.data)
        assert json.loads(gzip.decompress(compressed.data))==s
        assert 'Accept-Encoding' in compressed.headers['Vary']
        live=client.get('/api/snapshot?view=live')
        assert live.get_json()==APP.live_snapshot_payload(s)
        assert live.headers['Cache-Control']=='no-store'
        page=client.get('/api/closed-trades?scope=current&offset=50&limit=50')
        assert page.get_json()['rows'][0]['id']=='50'
        assert client.get('/api/closed-trades?limit=51').status_code==400


def test_ui_independent_paging_and_stale_warning_contract():
    js=(PATH.parent/'static/app.js').read_text(encoding='utf-8')
    html=(PATH.parent/'templates/index.html').read_text(encoding='utf-8')
    assert '/api/snapshot?view=live' in js
    assert '/api/closed-trades?' in js
    assert 'token !== closedPage.token' in js
    assert 'setInterval(() => refreshClosed(), 10000)' in js
    assert 'CANLI VERİ GÜNCELLENEMİYOR' in js and 'button.disabled = true' in js
    assert 'window.addEventListener("online"' in js
    assert html.index('id="closed"') < html.index('id="closedPrev"') < html.index('id="successor"')
    assert 'id="connectionWarning"' in html
