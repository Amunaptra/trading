"""Read-only, credential-free deployment inspection for the successor binding."""
import hashlib
import json
from pathlib import Path
import subprocess
import argparse
from datetime import datetime, timezone

ROOT = Path('/mnt/SlotEng/Project/trading')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--dns', action='store_true')
    parser.add_argument('--outbox', action='store_true')
    parser.add_argument('--record-outbox', action='store_true')
    args = parser.parse_args()
    if args.dns:
        subprocess.run(['docker','exec','ix-trading-entry-v2-feed-1','python3','-c',
            "import socket,json; print(json.dumps({'fapi_addresses':sorted(set(x[4][0] for x in socket.getaddrinfo('fapi.binance.com',443,type=socket.SOCK_STREAM)))}))"],
            check=True,timeout=20)
        return
    if args.outbox:
        import sys
        import time
        sys.path.insert(0,str(ROOT))
        from research_lab.cpc_successor_v1.signal_outbox_v2 import read_current
        path=ROOT/'research_lab/runtime/entry_v2_coverage/signal_plans.json'
        status=json.loads((path.parent/'status.json').read_text())
        payload=json.loads(path.read_text())
        current=read_current(path,membership_sha256=status['membership_sha256'],
            entry_policy_sha256=status['entry_policy_sha256'],now_ms=int(time.time()*1000))
        proof=dict(recorded_at=datetime.now(timezone.utc).isoformat(),
            bytes=path.stat().st_size,eligible_current_plans=len(current),
            published_at_ms=payload['published_at_ms'],snapshot_hash=payload['snapshot_hash'],
            plans=[{k:p[k] for k in ('symbol','side','close_time','prepared_at_ms','expires_at_ms',
                'entry_reference','stop_price','target_price','candidate_id','plan_hash')} for p in payload['plans']],
            orders_enabled=payload['orders_enabled'],consumer_state=payload['consumer_state'])
        if args.record_outbox:
            (ROOT/'research_lab/reports/successor_signal_outbox_first_publish_v2_20261004.json').write_text(json.dumps(proof,indent=2))
        print(json.dumps(proof,indent=2))
        return
    names = ['research_lab/cpc_successor_v1/run_coverage_feed_v2.py',
             'execution_layer_v4/run_manage_once.sh',
             'execution_layer_v4/lifecycle_reconcile_once.py',
             'execution_layer_v4/protect_position_once.py',
             'execution_layer_v4/src/binance_client.py',
             'execution_layer_v4/config/settings.json']
    hashes = {n: hashlib.sha256((ROOT/n).read_bytes()).hexdigest()
              if (ROOT/n).exists() else None for n in names}
    settings = json.loads((ROOT/names[-1]).read_text())
    status = json.loads((ROOT/'research_lab/runtime/entry_v2_coverage/status.json').read_text())
    lifecycle = json.loads((ROOT/'execution_layer_v4/runtime/positions_state.json').read_text())
    print(json.dumps(dict(hashes=hashes,
        environment=settings.get('environment'), base_url=settings.get('base_url'),
        risk=settings.get('risk'), normalization=settings.get('normalized_risk_sizing'),
        cpc=settings.get('cpc_runtime'),
        source={k: status.get(k) for k in ('health_state','health_reasons','generated_at_ms','execution_authority',
                                         'orders_enabled','counters','missing_context_symbols',
                                         'signal_publication','pending_history_repairs')},
        lifecycle_shape=list(lifecycle) if isinstance(lifecycle,dict) else 'list',
        containers=json.loads(subprocess.check_output(['docker','inspect',
            'ix-trading-entry-v2-feed-1','ix-trading-v4-manager-1',
            '--format','{{json .State}}']).decode().splitlines()[0])), indent=2))


if __name__ == '__main__':
    main()
