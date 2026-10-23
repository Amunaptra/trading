"""One bounded, read-only cohort diagnostic; no orders or reservations."""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path


def main():
    from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
    root = Path('/srv/ai-server/trading')
    gateway = DemoGateway(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
    original = gateway.client._request
    events = []
    lock = threading.Lock()
    def read(method, base, path, params=None, signed=False):
        if method.upper() != 'GET':
            raise RuntimeError('diagnostic_read_only')
        started = int(time.time()*1000)
        scoped = getattr(gateway.client._local, 'read_deadline_ms', None)
        reply = original(method, base, path, params, signed)
        error = reply.get('error')
        code = error.get('code') if isinstance(error, dict) else None
        # Only stable transport metadata. Never retain payload/query/credentials.
        with lock:
            events.append(dict(path=path, started_at_ms=started,
                duration_ms=int(time.time()*1000)-started, scoped=scoped is not None,
                ok=reply.get('ok') is True, http_status=reply.get('http_status'),
                error_code=code, attempts=reply.get('read_attempt_count')))
        return reply
    gateway.client._request = read
    started = int(time.time()*1000)
    deadline = started+14000
    outcomes = []
    symbols = ('ETHUSDT','SOLUSDT','XRPUSDT','BNBUSDT','DOGEUSDT','LINKUSDT','DOTUSDT','TRXUSDT')
    try:
        with ThreadPoolExecutor(max_workers=9) as outer:
            account = outer.submit(gateway.account, deadline_ms=deadline)
            rules = gateway.start_shared_rules(not_before_ms=started, deadline_ms=deadline)
            jobs = [(symbol, outer.submit(gateway.prerequisites, symbol,
                deadline_ms=deadline, shared_rules=rules)) for symbol in symbols]
            for name, job in [('ACCOUNT', account), *jobs]:
                try:
                    job.result()
                    outcomes.append(dict(name=name, ok=True))
                except Exception as exc:
                    outcomes.append(dict(name=name, ok=False, error_type=type(exc).__name__))
    finally:
        gateway.pool.shutdown(wait=True)
    report = root/'research_lab/reports'/('successor_shared_reads_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    result = dict(started_at_ms=started, duration_ms=int(time.time()*1000)-started,
        exchange_writes=0, outcomes=outcomes, events=events,
        metrics=gateway.client.read_metrics(), diagnostic_only=True)
    report.write_text(json.dumps(result, indent=2))
    print(json.dumps(dict(report=str(report), **result)))


if __name__ == '__main__':
    main()
