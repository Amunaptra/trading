"""Five anonymous Demo GETs; entry-minute Mark bounds, not a tick replay."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0, str(ROOT))
import tools
tools.__path__ = [str(STAGE / 'tools'), *tools.__path__]
import requests
from execution_layer_v4.src.successor_demo_dns_v2 import DemoDNSAdapter, DemoResolver
from tools.collect_successor_demo_mark_paths import validate_bars


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--followup-lifecycle', action='store_true',
                   help='All16 frozen later closures, entire owned minute envelope')
    a = p.parse_args()
    if a.output.exists() or a.output.resolve().parent != STAGE:
        raise ValueError('new_stage_output')
    source = STAGE / ('successor_matched_followup_sources_20261015_v1.json' if a.followup_lifecycle
                      else 'successor_post_reload_sources_20261014_v1.json')
    raw = source.read_bytes()
    doc = json.loads(raw)
    expected = 16 if a.followup_lifecycle else 5
    if doc['expected'] != expected or doc['matched'] != expected or doc['missing'] or len(doc['rows']) != expected:
        raise ValueError('whole_frozen_population')
    if a.followup_lifecycle and hashlib.sha256(raw).hexdigest() != 'aa9177e6df77a4547bf6b2b2b950925fab7bae6536ee60e814954fccddd5ece9':
        raise ValueError('frozen_followup_source_hash')
    base = 'https://demo-fapi.binance.com'
    rows = []
    with requests.Session() as session:
        session.trust_env = False
        session.mount(base + '/', DemoDNSAdapter(DemoResolver()))
        for r in doc['rows']:
            entry = int(datetime.fromisoformat(r['cash']['opened_at']).timestamp() * 1000)
            start = entry // 60000 * 60000
            exit_ms = int(datetime.fromisoformat(r['cash']['closed_at']).timestamp() * 1000)
            end = (exit_ms // 60000 + 1) * 60000 - 1 if a.followup_lifecycle else start + 59999
            count = (end - start + 1) // 60000
            if not entry < exit_ms or not 1 <= count <= 499:
                raise ValueError('bounded_owned_lifecycle')
            params = dict(symbol=r['cash']['symbol'], interval='1m', startTime=start,
                          endTime=end, limit=count)
            item = dict(candidate=r['candidate'], symbol=r['cash']['symbol'], entry_ms=entry,
                        exit_ms=exit_ms, params=params, ok=False, market_environment='binance_futures_demo')
            try:
                response = session.get(base + '/fapi/v1/markPriceKlines', params=params,
                                       timeout=(3, 8), allow_redirects=False)
                item['http_status'] = response.status_code
                if response.status_code == 200:
                    bars = validate_bars(response.json(), start, end, 60000)
                    item.update(bars=bars, ok=len(bars) == count,
                                complete_grid=[b['open_time'] for b in bars] == list(range(start,end+1,60000)))
                else:
                    item['error'] = 'HTTP_NOT_OK'
                rows.append(item)
                if response.status_code in (418, 429):
                    break
            except (requests.RequestException, ValueError) as exc:
                item['error'] = type(exc).__name__
                rows.append(item)
                break
    out = dict(captured_at=datetime.now(timezone.utc).isoformat(), rows=rows,
               source_sha256=hashlib.sha256(raw).hexdigest(), attempted_demo_gets=len(rows),
               signed_requests=0, exchange_writes=0, runtime_writes=0,
               intra_minute_order_available=False, no_retry=True,
               role=('OWNED_LIFECYCLE_MINUTE_ENVELOPE_INCLUDES_PARTIAL_PRE_ENTRY_AND_POST_EXIT'
                     if a.followup_lifecycle else 'ENTRY_MINUTE_MARK_BOUND_INCLUDES_PRE_ENTRY_AND_POST_FIRST_OBSERVATION'))
    with a.output.open('x', encoding='utf-8') as f:
        json.dump(out, f, sort_keys=True, indent=2)
    print(json.dumps(dict(attempted=len(rows), ok=sum(r['ok'] for r in rows))))


if __name__ == '__main__':
    main()
