"""Six-minute read-only full-cycle cadence evidence; no exchange calls."""
from datetime import datetime,timezone
import json
from pathlib import Path
import time


def main():
    root=Path('/srv/ai-server/trading')
    started=datetime.now(timezone.utc)
    report=root/'research_lab/reports'/('manage_cycle_observation_'+started.strftime('%Y%m%dT%H%M%SZ')+'.json')
    deadline=time.monotonic()+360;samples=[]
    print(json.dumps(dict(status='RUNNING_READ_ONLY',report=str(report),duration_seconds=360)),flush=True)
    while True:
        now=datetime.now(timezone.utc);sample=dict(at_utc=now.isoformat(),phase=int(now.timestamp())%300)
        for name in ['lifecycle_reconcile','profit_lock_mirror','successor_demo_consumer_v2']:
            path=root/'execution_layer_v4/runtime'/(name+'.json')
            try:
                value=json.loads(path.read_text())
                sample[name]=dict(age_seconds=round(now.timestamp()-path.stat().st_mtime,3),
                    updated_at=value.get('updated_at'),state=value.get('state'))
                if name=='profit_lock_mirror':
                    sample[name].update(write_status=value.get('write_status'),
                        actionable_count=value.get('actionable_count'),
                        private_read_errors=value.get('private_read_errors'),
                        stop_update_count=value.get('stop_update_count'),
                        publication_mode=value.get('publication_mode'))
            except (OSError,ValueError) as exc:
                sample[name]=dict(error_type=type(exc).__name__)
        samples.append(sample)
        if time.monotonic()>=deadline:break
        time.sleep(min(2,max(0,deadline-time.monotonic())))
    payload=dict(started_at=started.isoformat(),completed_at=datetime.now(timezone.utc).isoformat(),
        exchange_calls=0,exchange_writes=0,samples=samples,
        max_age_seconds={name:max(s[name].get('age_seconds',0) for s in samples)
            for name in ['lifecycle_reconcile','profit_lock_mirror','successor_demo_consumer_v2']},
        overall_goal_complete=False)
    pending=report.with_suffix('.tmp');pending.write_text(json.dumps(payload,indent=2));pending.replace(report)
    print(json.dumps(dict(status='COMPLETE',report=str(report),max_age_seconds=payload['max_age_seconds'])),flush=True)


if __name__=='__main__':main()
