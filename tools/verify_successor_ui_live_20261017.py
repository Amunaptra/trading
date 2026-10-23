"""Bounded same-host read-only HTTP proof after the UI-only rollout."""
from decimal import Decimal
import importlib.util
import json
from pathlib import Path
import time
import urllib.request

STAGE = Path('/tmp/successor_ui_scopes_20261017')


def get(path):
    start = time.monotonic()
    with urllib.request.urlopen('http://127.0.0.1:8094' + path, timeout=8) as response:
        raw = response.read(16 * 1024**2 + 1)
        assert len(raw) <= 16 * 1024**2, 'http_body_bound'
        assert response.status == 200
    return raw, round(time.monotonic() - start, 3)


def main():
    installed = json.loads((STAGE / 'installed.json').read_text())
    proof = dict(installed=installed, exchange_requests=0, financial_writes=0)
    try:
        try:
            health, proof['health_seconds'] = get('/api/health')
        except TimeoutError:
            proof['initial_health_timeout_after_reload'] = True
            time.sleep(3)
            health, proof['health_seconds'] = get('/api/health')
        proof['health_response'] = json.loads(health)
        raw, proof['snapshot_seconds'] = get('/api/snapshot')
        payload = json.loads(raw)
        scopes = payload['closed_evaluation_scopes']
        cash, clean, excluded = (scopes[k] for k in ('source_cash', 'clean_diagnostic', 'excluded_diagnostic'))
        assert cash['closed_count'] == clean['closed_count'] + excluded['closed_count']
        assert payload['pnl']['net_pnl_usdt'] == clean['net_pnl_usdt']
        delta = Decimal(str(cash['net_pnl_usdt'])) - Decimal(str(clean['net_pnl_usdt'])) - Decimal(str(excluded['net_pnl_usdt']))
        assert abs(delta) <= Decimal('0.000002'), 'scope_cash_identity'
        assert len(payload['closed_trades_evaluation_excluded']) <= 128
        assert all(row['evaluation_eligible'] is not True for row in payload['closed_trades_evaluation_excluded'])
        page, _ = get('/')
        assert b'20261017-evaluation-scopes-polling-v1' in page
        asset, _ = get('/static/app.js?v=20261017-evaluation-scopes-polling-v1')
        assert b'let snapshotRequest = null;' in asset and b'controller.abort(), 8000' in asset
        proof.update(http_passed=True, scopes=scopes, snapshot_bytes=len(raw))
    except Exception as error:
        proof.update(http_passed=False, error=type(error).__name__ + ':' + str(error),
                     no_automatic_financial_or_container_restart=True)
    spec = importlib.util.spec_from_file_location('guard', '/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py')
    guard = importlib.util.module_from_spec(spec); spec.loader.exec_module(guard); guard.guards()
    proof['financial_guards_unchanged'] = True
    dest = Path(installed['backup']) / 'live_http.json'
    with dest.open('x') as stream:
        json.dump(proof, stream, indent=2)
    print(json.dumps(proof))


if __name__ == '__main__':
    main()
