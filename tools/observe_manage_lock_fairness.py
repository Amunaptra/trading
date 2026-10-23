"""Bounded read-only proof that the normal manager refreshes profit-lock."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import time


def main():
    from tools.verify_successor_full_universe import account_evidence
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    root=Path('/srv/ai-server/trading');runtime=root/'execution_layer_v4/runtime'
    backup=root/'backups/manage_lock_fairness_20261006T140052Z'
    installed=json.loads((backup/'install.json').read_text())
    started=datetime.now(timezone.utc);deadline=time.monotonic()+45;samples=[]
    while True:
        report=json.loads((runtime/'profit_lock_mirror.json').read_text())
        stamp=datetime.fromisoformat(report['updated_at'].replace('Z','+00:00'))
        age=(datetime.now(timezone.utc)-stamp).total_seconds()
        samples.append(dict(at_utc=datetime.now(timezone.utc).isoformat(),updated_at=report['updated_at'],age_seconds=age,status=report.get('status')))
        if stamp>=started and age<20 or time.monotonic()>=deadline:break
        time.sleep(2)
    consumer=json.loads((runtime/'successor_demo_consumer_v2.json').read_text())
    settings_sha=hashlib.sha256((root/'execution_layer_v4/config/settings.json').read_bytes()).hexdigest()
    activation_sha=hashlib.sha256((root/'execution_layer_v4/config/successor_demo_activation_v2.json').read_bytes()).hexdigest()
    proof=dict(profit_lock_refreshed=stamp>=started and age<20,samples=samples,
        consumer_state=consumer['state'],account=account_evidence(root),
        policy_unchanged=settings_sha==installed['settings_sha'] and activation_sha==installed['activation_sha'],
        exchange_writes=0,overall_goal_complete=False)
    name='observation_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json'
    atomic(backup/name,proof)
    print(json.dumps(dict(report=str(backup/name),profit_lock_refreshed=proof['profit_lock_refreshed'],
        latest_age_seconds=age,consumer_state=proof['consumer_state'],policy_unchanged=proof['policy_unchanged'])))


if __name__=='__main__':main()
