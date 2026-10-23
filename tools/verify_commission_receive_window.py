"""Observe live startup and natural fee read; no explicit exchange request."""
from datetime import datetime,timezone
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
NEW='bf48f5b8c950a4772be79e5dc41fec1d52733b7b91d60004870973149694d926'


def main():
    p=argparse.ArgumentParser();p.add_argument('--backup',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--prior-proof',type=Path);args=p.parse_args()
    if args.output.resolve().parent!=STAGE or args.output.exists():raise ValueError('new_stage_output')
    saved=args.backup.resolve()
    if not saved.is_relative_to(ROOT/'backups'):raise ValueError('backup_scope')
    deployment=json.loads((saved/'deployment.json').read_bytes())
    if not deployment['applied'] or deployment['new_sha256']!=NEW or not deployment['feed_restart_completed']:raise ValueError('applied_exact_deployment')
    for name,pin in deployment['unchanged_pins'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=pin:raise ValueError('unchanged_file_drift')
    module=ROOT/'research_lab/cpc_successor_v1/entry_market_capture_v2.py'
    if hashlib.sha256(module.read_bytes()).hexdigest()!=NEW:raise ValueError('live_module_drift')
    state=json.loads((ROOT/'research_lab/runtime/entry_v2_coverage/status.json').read_bytes())
    containers={}
    for name in ('ix-trading-entry-v2-feed-1',*deployment['protected_containers_before']):
        raw=json.loads(subprocess.check_output(['docker','inspect',name]))[0]['State']
        containers[name]={k:raw[k] for k in ('Status','StartedAt','Restarting')}
    for name,before in deployment['protected_containers_before'].items():
        if containers[name]!=before:raise ValueError('protected_container_changed')
    lake=ROOT/'data_lake/cpc_successor/entry_v2_coverage';envelope=json.loads((lake/'durable_head.json').read_bytes());head=envelope['head']
    if head['day']!=datetime.now(timezone.utc).date().isoformat():raise ValueError('head_day')
    natural=[];scanned=0
    for number in (head['segment']-1,head['segment']):
        if number<1:continue
        path=lake/('date='+head['day'])/('segment=%06d.jsonl'%number)
        limit=head['segment_bytes'] if number==head['segment'] else path.stat().st_size
        start=max(0,limit-4*1024**2)
        with path.open('rb') as stream:stream.seek(start);raw=stream.read(limit-start)
        scanned+=len(raw);lines=raw.splitlines(keepends=True)
        if start:lines=lines[1:]
        for line in lines:
            if not line.endswith(b'\n') or b'"kind":"MARKET_JOB_RESULT"' not in line:continue
            event=json.loads(line)
            if event['recorded_at_ms']<=deployment['applied_at_ms']:continue
            result=event['result'];counts=(result.get('market') or {}).get('request_counts') or {}
            if counts.get('demo_commission_recv_window_ms')==60000:
                natural.append(dict(symbol=result['symbol'],source_close=result['close_time'],job_status=result['status'],
                    completed_at_ms=result['completed_at_ms'],receive_window_ms=60000,
                    demo_commission_get_attempts=counts.get('demo_commission_get_attempts'),
                    exchange_codes=[e.get('exchange_code') for e in result.get('market_read_failures',[])]))
    now=time.time_ns()//1000000
    retained_proof=None
    if args.prior_proof:
        if args.prior_proof.resolve().parent!=STAGE:raise ValueError('prior_proof_scope')
        prior_raw=args.prior_proof.read_bytes();prior=json.loads(prior_raw)
        if (prior['deployment']!=deployment or prior['module_sha256']!=NEW or not prior['natural_reads']
                or any(r['receive_window_ms']!=60000 for r in prior['natural_reads'])):raise ValueError('prior_natural_proof_identity')
        retained_proof=dict(path=str(args.prior_proof),sha256=hashlib.sha256(prior_raw).hexdigest(),captured_at=prior['captured_at'])
    proof=dict(captured_at=datetime.now(timezone.utc).isoformat(),deployment=deployment,containers=containers,
        module_sha256=NEW,natural_reads=natural,tail_bytes_read=scanned,feed_status_age_ms=now-state['generated_at_ms'],
        feed_health=state['health_state'],health_reasons=state['health_reasons'],connected=state['connected'],
        subscription_acknowledged=state['subscription_acknowledged'],history_checkpoint=state['history_checkpoint'],
        current_contexts=state['context_cache_count'],pending_history_symbols=state['history_recovery']['pending_symbols'],
        missing_context_symbols=state['missing_context_symbols'],context_errors=state['context_errors'],
        prior_verified_natural_proof=retained_proof,
        quality='NATURAL_READ_VERIFIED' if natural else 'PRIOR_NATURAL_READ_VERIFIED_CURRENT_HEALTH_REFRESH' if retained_proof else 'WAITING_FOR_NATURAL_COMMISSION_READ',
        extra_exchange_calls=0,orders_sent=0,economic_cure=False)
    with args.output.open('x',encoding='utf-8') as f:json.dump(proof,f,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in proof.items() if k not in ('deployment','history_checkpoint')}))


if __name__=='__main__':main()
