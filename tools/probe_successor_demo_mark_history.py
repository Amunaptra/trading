"""Anonymous bounded Demo mark history probe; no secrets/writer capabilities."""
from datetime import datetime, timezone
from pathlib import Path
import json
import requests

from execution_layer_v4.src.successor_demo_dns_v2 import DemoDNSAdapter, DemoResolver

ROOT = Path('/srv/ai-server/trading')
BASE = 'https://demo-fapi.binance.com'
PATH = '/fapi/v1/markPriceKlines'
inventory = json.loads((ROOT/'research_lab/reports/successor_natural_loss_inventory_20261009T185338Z.json').read_text())['rows']
selected = [r for r in inventory if r['symbol'] in ('USUSDT','KAIAUSDT')
            and r['opened_at'].startswith('2026-10-09')]
if len(selected) != 2:
    raise ValueError('fixed_two_case_probe_required')
session = requests.Session()
session.trust_env = False
session.mount(BASE+'/', DemoDNSAdapter(DemoResolver()))
results = []
for row in selected:
    entry_ms = int(datetime.fromisoformat(row['opened_at']).timestamp()*1000)
    exit_ms = int(datetime.fromisoformat(row['closed_at']).timestamp()*1000)
    start = (entry_ms//60_000)*60_000
    end = (exit_ms//60_000+1)*60_000-1
    params = dict(symbol=row['symbol'], interval='1m', startTime=start, endTime=end, limit=20)
    if end-start > 20*60_000:
        raise ValueError('probe_time_window_bound')
    try:
        response = session.get(BASE+PATH, params=params, timeout=(3, 8), allow_redirects=False)
        body = response.json()
        record = dict(symbol=row['symbol'], candidate=row['successor_candidate_id'],
            outcome=row['outcome'], entry_price=row['entry_price'], exit_price=row['exit_price'],
            entry_ms=entry_ms, exit_ms=exit_ms, params=params, http_status=response.status_code,
            ok=response.ok and isinstance(body, list), market_environment='binance_futures_demo',
            original_stop=row['signal_plan']['stop_price'], target=row['signal_plan']['target_price'])
        if record['ok']:
            if len(body) > 20:
                raise ValueError('response_count_bound')
            record['bars'] = body
        else:
            record['error_code'] = body.get('code') if isinstance(body, dict) else 'NON_LIST_RESPONSE'
        results.append(record)
    except (requests.RequestException, ValueError) as exc:
        results.append(dict(symbol=row['symbol'], ok=False, error_type=type(exc).__name__))
    print(json.dumps({k:v for k,v in results[-1].items() if k not in ('bars','params')}), flush=True)
session.close()
path = ROOT/'research_lab/reports'/('successor_demo_mark_history_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
path.write_text(json.dumps(dict(rows=results, exchange_get_attempts=2, exchange_writes=0,
    financial_writes=0, signed_requests=0, endpoint=BASE+PATH,
    interpretation='DEMO_MARK_OHLC_NOT_LAST_PRICE_FILL_OR_INTRABAR_ORDER'), indent=2))
print(json.dumps(dict(report=str(path), ok=sum(r['ok'] for r in results))))
