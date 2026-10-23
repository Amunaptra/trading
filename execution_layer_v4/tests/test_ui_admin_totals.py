"""UI-only auth/session and bounded page totals, never exchange writes."""
import copy
import importlib.util
from pathlib import Path
from unittest.mock import patch
from werkzeug.security import generate_password_hash

spec=importlib.util.spec_from_file_location('admin_totals_ui',Path(__file__).resolve().parents[1]/'ui/app.py')
UI=importlib.util.module_from_spec(spec);spec.loader.exec_module(UI)


def sample():
    rows=[dict(id=str(i),symbol='AAAUSDT' if i%2 else 'BBBUSDT',
               side='long',realized_pnl_usdt='0.2',commission_usdt='0.05',net_pnl_usdt='0.15') for i in range(70)]
    return dict(closed_trades=rows,closed_trades_all=rows,closed_trades_evaluation_excluded=[])


def test_totals_filter_before_paging_and_exact_decimal():
    snapshot=sample();before=copy.deepcopy(snapshot)
    first=UI.closed_page_payload(snapshot,{'limit':'10'})
    second=UI.closed_page_payload(snapshot,{'offset':'50','limit':'10'})
    assert first['totals']==second['totals']
    assert first['totals']['net_pnl_usdt']=='10.50'
    assert first['totals']['commission_usdt']=='3.50'
    assert UI.closed_page_payload(snapshot,{'q':'AAA'})['totals']['net_pnl_usdt']=='5.25'
    assert snapshot==before


def test_missing_nonfinite_cash_never_zero_imputed():
    s=sample();s['closed_trades'][0].pop('net_pnl_usdt')
    assert UI.closed_page_payload(s,{})['totals']['net_pnl_usdt'] is None
    s['closed_trades'][0]['net_pnl_usdt']='NaN'
    assert UI.closed_page_payload(s,{})['totals']['net_pnl_usdt'] is None
    assert UI.closed_page_payload(s,{'q':'MISSING'})['totals']['net_pnl_usdt']=='0'


def test_real_hash_login_persists_with_separate_cookie_and_other_app_cookie():
    auth=dict(username='admin',password_hash=generate_password_hash('fixture-only-password'),session_secret='fixture-session-secret')
    with patch.object(UI,'load_admin_auth',return_value=auth):
        app=UI.create_app();app.template_folder=str(Path(UI.__file__).parent/'templates');client=app.test_client()
        assert client.get('/admin').status_code==302
        assert client.post('/admin/login',data={'username':'admin','password':'wrong'}).status_code==401
        reply=client.post('/admin/login',data={'username':' admin ','password':'fixture-only-password'})
        assert reply.status_code==302
        assert 'v4_admin_session=' in reply.headers['Set-Cookie']
        client.set_cookie('session','other-app-cookie')
        assert client.get('/admin').status_code==200
        assert client.post('/admin/logout').status_code==302
        assert client.get('/admin').status_code==302


def test_default_other_app_session_does_not_grant_admin():
    app=UI.create_app();client=app.test_client();client.set_cookie('session','untrusted')
    assert client.get('/api/admin/config').status_code==401
