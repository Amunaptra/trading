"""Fixed-cohort anonymous Demo mark OHLC, bounded GET-only cold collection."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import math
import time

import requests
from execution_layer_v4.src.successor_demo_dns_v2 import DemoDNSAdapter, DemoResolver

ROOT = Path('/srv/ai-server/trading')
BASE = 'https://demo-fapi.binance.com'
PATH = '/fapi/v1/markPriceKlines'


def validate_bars(raw, start, end, step):
    if not isinstance(raw, list) or len(raw) > 499:
        raise ValueError('mark_response_shape_or_bound')
    rows = []
    for r in raw:
        if not isinstance(r, list) or len(r) < 7 or type(r[0]) is not int or type(r[6]) is not int:
            raise ValueError('mark_bar_invalid')
        if not start <= r[0] <= end or r[0] % step or r[6] != r[0]+step-1:
            raise ValueError('mark_bar_clock_invalid')
        op, hi, lo, cl = (float(v) for v in r[1:5])
        if (not all(math.isfinite(v) and v > 0 for v in (op, hi, lo, cl))
                or lo > min(op, cl) or hi < max(op, cl)):
            raise ValueError('mark_bar_geometry_invalid')
        rows.append(dict(open_time=r[0], open=r[1], high=r[2], low=r[3], close=r[4], close_time=r[6]))
    if len({r['open_time'] for r in rows}) != len(rows):
        raise ValueError('mark_duplicate_bar')
    rows.sort(key=lambda r:r['open_time'])
    return rows


def main():
    source = ROOT/'research_lab/reports/successor_natural_loss_inventory_20261009T185338Z.json'
    raw = source.read_bytes()
    cohort = json.loads(raw)['rows']
    if len(cohort) != 100:
        raise ValueError('fixed100_required')
    session = requests.Session()
    session.trust_env = False
    session.mount(BASE+'/', DemoDNSAdapter(DemoResolver()))
    results, calls, estimated_weight, stopped = [], 0, 0, False
    for row in cohort:
        entry_ms = int(datetime.fromisoformat(row['opened_at']).timestamp()*1000)
        exit_ms = int(datetime.fromisoformat(row['closed_at']).timestamp()*1000)
        if not entry_ms < exit_ms or exit_ms-entry_ms > 24*3_600_000:
            raise ValueError('cohort_lifecycle_clock_bound')
        end = (exit_ms//60_000+1)*60_000-1+120*60_000
        start = (entry_ms//60_000)*60_000-30*60_000
        step = 60_000 if (end-start+1)//60_000 <= 499 else 300_000
        start = (start//step)*step
        end = (end//step+1)*step-1
        count = (end-start+1)//step
        if count > 499:
            raise ValueError('mark_query_count_bound')
        params = dict(symbol=row['symbol'], interval='1m' if step==60_000 else '5m',
            startTime=start, endTime=end, limit=count)
        record = dict(candidate=row['successor_candidate_id'], symbol=row['symbol'], side=row['side'],
            outcome=row['outcome'], net=row['net_pnl_usdt'], entry_ms=entry_ms, exit_ms=exit_ms,
            actual_entry=row['entry_price'], original_stop=row['signal_plan']['stop_price'],
            target=row['signal_plan']['target_price'], qty=row['qty'], interval_ms=step,
            params=params, market_environment='binance_futures_demo', endpoint=BASE+PATH)
        try:
            calls += 1
            estimated_weight += 1 if count < 100 else 2
            if calls > 100 or estimated_weight > 200:
                raise ValueError('request_or_weight_bound')
            response = session.get(BASE+PATH, params=params, timeout=(3, 8), allow_redirects=False)
            record['http_status'] = response.status_code
            if response.status_code in (418, 429):
                record.update(ok=False, error_type='RATE_LIMIT_STOP_NO_RETRY')
                stopped = True
            elif response.ok:
                bars = validate_bars(response.json(), start, end, step)
                record.update(ok=True, bars=bars, expected_bars=count,
                    complete_grid=[r['open_time'] for r in bars] == list(range(start, end+1, step)))
            else:
                record.update(ok=False, error_type='HTTP_'+str(response.status_code))
        except (requests.RequestException, ValueError) as exc:
            record.update(ok=False, error_type=type(exc).__name__)
        results.append(record)
        if len(results)%10 == 0 or stopped:
            print(json.dumps(dict(done=len(results), ok=sum(r['ok'] for r in results),
                complete=sum(r.get('complete_grid', False) for r in results), stopped=stopped)), flush=True)
        if stopped:
            break
        time.sleep(.35)
    session.close()
    path = ROOT/'research_lab/reports'/('successor_demo_mark_paths_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    proof = dict(rows=results, source=str(source), source_sha256=hashlib.sha256(raw).hexdigest(),
        exchange_get_attempts=calls, estimated_request_weight=estimated_weight, stopped_rate_limit=stopped,
        exchange_writes=0, financial_writes=0, signed_requests=0,
        role='DEMO_MARK_OHLC_NOT_LAST_PRICE_FILL_OR_INTRABAR_ORDER', post_close_minutes=120)
    path.write_text(json.dumps(proof, indent=2), encoding='utf-8')
    print(json.dumps(dict(report=str(path), done=len(results), ok=sum(r['ok'] for r in results),
        complete=sum(r.get('complete_grid', False) for r in results), requests=calls)))


if __name__ == '__main__':
    main()
