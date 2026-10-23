"""Process-local timing of unchanged canonical engineering test behavior.

Financial authority and cleanup remain exclusively in the established runner.
Never record request parameters, responses, account bodies, or exceptions.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
import functools
import json
from pathlib import Path
import threading
import time
import sys
from unittest.mock import patch


class Timing:
    def __init__(self, limit=512):
        self.events = []
        self.dropped = 0
        self.limit = limit
        self.lock = threading.Lock()

    def record(self, kind, start, symbol=None, **extra):
        event = dict(kind=kind, started_at_ms=start,
                     finished_at_ms=int(time.time()*1000), symbol=symbol, **extra)
        with self.lock:
            if len(self.events) < self.limit:
                self.events.append(event)
            else:
                self.dropped += 1

    def wrap(self, kind, method, symbol=None):
        @functools.wraps(method)
        def measured(instance, *args, **kwargs):
            started = int(time.time()*1000)
            name = symbol(args, kwargs) if symbol else None
            try:
                return method(instance, *args, **kwargs)
            finally:
                self.record(kind, started, name)
        return measured

    def admission(self, method):
        @contextmanager
        def measured(instance):
            waiting = int(time.time()*1000)
            with method(instance) as allowed:
                entered = int(time.time()*1000)
                try:
                    yield allowed
                finally:
                    self.record('ENTRY_ADMISSION_WINDOW', entered,
                                wait_ms=entered-waiting, allowed=allowed)
        return measured

    def reads(self, method):
        @functools.wraps(method)
        def measured(instance, verb, base, path, *args, **kwargs):
            if verb.upper() != 'GET':
                return method(instance, verb, base, path, *args, **kwargs)
            started = int(time.time()*1000)
            reply = None
            try:
                reply = method(instance, verb, base, path, *args, **kwargs)
                return reply
            finally:
                fields = dict(path=path if path in instance_get_paths() else 'OTHER',
                    scoped=getattr(instance._local, 'read_deadline_ms', None) is not None)
                if isinstance(reply, dict):
                    fields.update(ok=reply.get('ok') is True,
                        http_status=reply.get('http_status'),
                        attempts=reply.get('read_attempt_count'))
                    error = reply.get('error')
                    code = error.get('code') if isinstance(error, dict) else None
                    safe = ('ReadTimeout','ConnectTimeout','ConnectionError',
                            'READ_DEADLINE_EXHAUSTED','NON_JSON_RESPONSE','MISSING_CREDENTIALS')
                    fields['error_code'] = code if type(code) is int or code in safe else None
                self.record('DEMO_GET', started, **fields)
        return measured


def instance_get_paths():
    from execution_layer_v4.src.successor_demo_transport_v2 import GET_PATHS
    return GET_PATHS


def main():
    import tools
    tools.__path__ = [str(Path(__file__).resolve().parent), *tools.__path__]
    if sys.argv[1:] == ['--profile-unit-tests']:
        import unittest
        suite = unittest.defaultTestLoader.loadTestsFromName('tools.test_profile_successor_capacity_demo')
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        raise SystemExit(0 if result.wasSuccessful() and result.testsRun == 7 and not result.skipped else 1)
    if not any(flag in sys.argv for flag in ('--capacity10','--loaded8-profile','--loaded-capacity10')) or '--validate-only' in sys.argv:
        raise ValueError('capacity_engineering_profile_only')
    from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
    from execution_layer_v4.src.successor_batch_v2 import BatchAdmission
    from execution_layer_v4.src.successor_reservations_v2 import SuccessorReservations
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    from tools.test_successor_parallel_demo import main as established_main, ROOT
    timing = Timing()
    def request_symbol(args, unused):
        return args[0].get('symbol') if args and isinstance(args[0], dict) else None
    patches = [patch.object(DemoGateway, 'submit_entry', timing.wrap(
        'ENTRY_POST', DemoGateway.submit_entry, request_symbol)),
        patch.object(DemoGateway, 'ensure_protection', timing.wrap(
            'ENSURE_PROTECTION', DemoGateway.ensure_protection, request_symbol)),
        patch.object(SuccessorReservations, 'reserve', timing.wrap('RESERVATION', SuccessorReservations.reserve)),
        patch.object(SuccessorReservations, 'claim_submit', timing.wrap('DURABLE_CLAIM', SuccessorReservations.claim_submit)),
        patch.object(BatchAdmission, 'submit_window', timing.admission(BatchAdmission.submit_window)),
        patch.object(DemoTransport, '_request', timing.reads(DemoTransport._request))]
    from contextlib import ExitStack
    try:
        with ExitStack() as stack:
            for item in patches:
                stack.enter_context(item)
            established_main()
    finally:
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        report = ROOT/'research_lab/reports'/('successor_capacity_profile_'+stamp+'.json')
        with report.open('x') as stream:
            import hashlib
            json.dump(dict(events=timing.events, dropped=timing.dropped,
                           profile_only_no_acceptance_claim=True,
                           profiler_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                           canonical_code_modified=False), stream, indent=2)
        print(json.dumps(dict(profile_report=str(report), events=len(timing.events))), flush=True)


if __name__ == '__main__':
    main()
