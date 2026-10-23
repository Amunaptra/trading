"""Bounded read-only evidence; no audit lock, file rewrite or market request."""
from collections import Counter
import argparse
import hashlib
import json
from pathlib import Path
import time

ROOT=Path('/mnt/SlotEng/Project/trading')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path)
    parser.add_argument('--backup',type=Path)
    args=parser.parse_args()
    runtime=ROOT/'research_lab/runtime/entry_v2_coverage'
    status=json.loads((runtime/'status.json').read_bytes())
    cached=json.loads((runtime/'history_checkpoint.json').read_bytes())
    after=status['started_at_ms']
    histories=cached['histories']
    rows=[row for history in histories.values() for row in history
        if row.get('received_at_ms',0)>=after]
    lake=ROOT/'data_lake/cpc_successor/entry_v2_coverage'
    head=json.loads((lake/'durable_head.json').read_bytes())['head']
    path=lake/('date='+head['day'])/('segment=%06d.jsonl'%head['segment'])
    # Ignore any uncommitted suffix. Do not scan all historical audit segments.
    limit=head['segment_bytes'];start=max(0,limit-2097152)
    with path.open('rb') as stream:
        stream.seek(start);raw=stream.read(limit-start)
    if start:raw=raw.partition(b'\n')[2]
    audit=[]
    for line in raw.splitlines():
        record=json.loads(line)
        if record.get('kind')=='LIVE_CLOSED_RECEIPT' and record.get('recorded_at_ms',0)>=after:
            audit.append(record['receipt'])
    output=dict(inspected_at_ms=int(time.time()*1000),source_started_at_ms=after,
        source_age_ms=int(time.time()*1000)-status['generated_at_ms'],
        connected=status.get('connected'),subscription_acknowledged=status.get('subscription_acknowledged'),
        checkpoint_saved_at_ms=cached['saved_at_ms'],
        cached_symbols=len(histories),post_restart_checkpoint_rows=len(rows),
        checkpoint_volume_quality=dict(Counter(row.get('volume_quality','ABSENT') for row in rows)),
        checkpoint_samples=[{key:row.get(key) for key in
            ('symbol','close_time','received_at_ms','volume','volume_quality')} for row in rows[:3]],
        committed_tail_bytes_read=len(raw),post_restart_audit_receipts=len(audit),
        audit_volume_quality=dict(Counter(row.get('volume_quality','ABSENT') for row in audit)),
        audit_samples=[{key:row.get(key) for key in
            ('symbol','close_time','received_at_ms','volume','volume_quality')} for row in audit[:3]],
        evidence_scope='Bounded committed tail and runtime checkpoint, not economic performance')
    if args.backup:
        if args.backup.resolve().parent!=ROOT/'backups':raise ValueError('exact_backup_required')
        proof=json.loads((args.backup/'proof.json').read_bytes())
        def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
        output.update(installed_sources_match=all(sha(ROOT/name)==value for name,value in proof['installed_hashes'].items()),
            protected_boundaries_unchanged=all(sha(ROOT/name)==value for name,value in proof['boundary_hashes'].items()),
            original_activation_restored=json.loads((ROOT/'execution_layer_v4/config/successor_demo_activation_v2.json').read_bytes())
                ==json.loads((args.backup/'activation.json').read_bytes()),backup=str(args.backup))
    if args.output:
        if args.output.resolve().parent!=ROOT/'research_lab/reports':raise ValueError('reports_only')
        with args.output.open('x',encoding='utf-8') as target:json.dump(output,target,indent=2)
    print(json.dumps(output,indent=2))


if __name__=='__main__':main()
