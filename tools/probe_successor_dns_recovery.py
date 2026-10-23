"""Isolated resolver-stall injection followed by real signed Demo read recovery.

No network/global resolver changes, orders, config changes or service restarts.
Does not prove an actual office internet outage or order-write recovery.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import threading
import time


def main():
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    from tools.verify_successor_full_universe import bounded_load
    root = Path('/srv/ai-server/trading')
    paths = ('execution_layer_v4/src/successor_demo_transport_v2.py',
             'execution_layer_v4/src/successor_demo_dns_v2.py',
             'execution_layer_v4/config/settings.json',
             'execution_layer_v4/config/successor_demo_activation_v2.json')
    hashes = {p: hashlib.sha256((root/p).read_bytes()).hexdigest() for p in paths}
    client = DemoTransport(bounded_load(root/paths[2]))
    resolver = client._dns_resolver
    original_lookup = resolver._lookup
    release = threading.Event()
    entered = threading.Event()

    def delayed_lookup(ticket):
        entered.set()
        # Safety upper bound if the probe itself fails before releasing.
        release.wait(8)
        original_lookup(ticket)

    resolver._lookup = delayed_lookup
    started = time.monotonic()
    try:
        with client.read_deadline(int(time.time()*1000)+5000):
            stalled = client.demo_get('/fapi/v2/account', signed=True)
        stalled_ms = round((time.monotonic()-started)*1000)
        before = client.read_metrics()
    finally:
        resolver._lookup = original_lookup
        release.set()
    # Fresh normal call through unchanged transport; no special success return.
    recovered_start = time.monotonic()
    with client.read_deadline(int(time.time()*1000)+5000):
        recovered = client.demo_get('/fapi/v2/account', signed=True)
    after = client.read_metrics()
    unchanged = all(hashlib.sha256((root/p).read_bytes()).hexdigest()==h for p,h in hashes.items())
    checks = dict(injection_entered=entered.is_set(), stalled_read_failed=stalled.get('ok') is False,
        stall_bounded=stalled_ms <= 5500, one_pending_lookup=before['dns']['lookups']==1,
        timeout_recorded=before['dns']['wait_timeouts']>=1,
        fresh_signed_read_recovered=recovered.get('ok') is True,
        worker_completed=after['dns']['lookup_inflight'] is False,
        no_configuration_or_source_change=unchanged)
    proof = dict(evidence_tier='ISOLATED_INJECTED_DNS_STALL_REAL_SIGNED_READ',
        passed=all(checks.values()), checks=checks, stalled_elapsed_ms=stalled_ms,
        recovery_elapsed_ms=round((time.monotonic()-recovered_start)*1000),
        metrics_before=before, metrics_after=after, source_hashes=hashes,
        exchange_writes=0, financial_writes=0, service_restarts=0,
        actual_network_outage_proven=False, order_recovery_proven=False)
    session = getattr(client._local, 'session', None)
    if session is not None:
        session.close()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    report = root/'research_lab/reports'/('successor_dns_recovery_'+stamp+'.json')
    with report.open('x') as stream:
        json.dump(proof, stream, indent=2)
    print(json.dumps(dict(report=str(report), **proof)), flush=True)
    raise SystemExit(0 if proof['passed'] else 1)


if __name__ == '__main__':
    main()
