"""Read-only verification of the observation rollout, no signed API calls."""
import hashlib
import json
from pathlib import Path
import time
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    deployment=json.loads((STAGE/'successor_read_timing_deployment_20261013_v1.json').read_bytes())
    backup=Path(deployment['backup'])
    if not backup.resolve().is_relative_to(ROOT/'backups'):raise ValueError('backup_scope')
    activation=json.loads((backup/'activation.json').read_bytes())
    if sha(ROOT/'execution_layer_v4/successor_demo_consumer_v2.py')!=deployment['consumer_after']:
        raise ValueError('consumer_drift')
    if any(sha(ROOT/n)!=digest for n,digest in deployment['unchanged_files'].items()):
        raise ValueError('financial_config_or_native_drift')
    raw=(ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_bytes()
    status=json.loads(raw);now=time.time_ns()//1000000
    if not 0<=now-status['generated_at_ms']<5000 or status['state']!='ACTIVE_DEMO' or status['orders_enabled'] is not True:
        raise ValueError('fresh_active_demo_required')
    if status['counters']['started_at_ms']<=activation['stopped_at_ms']:raise ValueError('old_consumer_still_reported')
    samples=[r for r in status.get('recent_attempts',[]) if 'initial_read_timing' in r.get('preparation_trace',{})]
    proof=dict(captured_at_ms=now,backup=str(backup),consumer_sha256=deployment['consumer_after'],
        activation_verified=True,original_native_and_configs_unchanged=True,
        consumer_started_at_ms=status['counters']['started_at_ms'],state=status['state'],
        current_reservations=status['active_reservations'],new_timed_attempt_samples=samples,
        natural_timing_evidence_observed=bool(samples),current_exchange_protection_freshly_verified=False,
        no_new_polling_service=True,no_order_policy_change=True,economic_cure=False,
        lifecycle_or_collector_restarted=False,process_only_counters_reset_expected=True)
    target=STAGE/'successor_read_timing_live_proof_20261013_v1.json'
    with target.open('x',encoding='utf-8') as out:json.dump(proof,out,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()
