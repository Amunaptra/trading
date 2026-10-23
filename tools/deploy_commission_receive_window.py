"""Only commission reader code + scoped feed reload; V4/Collector unchanged."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import py_compile
import shutil
import subprocess
import time

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_commission_window_20261014')
MODULE='research_lab/cpc_successor_v1/entry_market_capture_v2.py'
OLD='585231ffc4387e03709c94fefb92d46523e5e4071793d9e776086b86b66097ef'
NEW='bf48f5b8c950a4772be79e5dc41fec1d52733b7b91d60004870973149694d926'
FEED='ix-trading-entry-v2-feed-1'
PROTECTED=('ix-trading-v4-manager-1','ix-trading-collector-1')
PINS={'execution_layer_v4/config/settings.json':'a5e4ec6ba92718bd3bf5ebc228271b4e56cf84315c8a61c202c0fed526fa8690',
      'research_lab/cpc_successor_v1/entry_window_v2.py':'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224',
      'research_lab/cpc_successor_v1/entry_market_capture_capacity64.py':'41463ff47c5df1b9244be92ca40b166cd88ced8eeb8e1b924bd0e106319656ed',
      'execution_layer_v4/profit_lock_mirror_once.py':'3f14b9e0de1a553aa39cfc5df9af08374d19440beffc0ffdc92191ec922cad01'}


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def container(name):
    state=json.loads(subprocess.check_output(['docker','inspect',name]))[0]['State']
    return {k:state[k] for k in ('Status','StartedAt','Restarting')}


def main():
    p=argparse.ArgumentParser();p.add_argument('--apply',action='store_true');p.add_argument('--rollback',type=Path);args=p.parse_args()
    target=ROOT/MODULE;source=STAGE/MODULE;old,new=OLD,NEW
    if args.rollback:
        saved=args.rollback.resolve()
        if not saved.is_relative_to(ROOT/'backups'):raise ValueError('rollback_scope')
        proof=json.loads((saved/'deployment.json').read_bytes())
        if proof.get('new_sha256')!=NEW or proof.get('old_sha256')!=OLD or proof.get('applied') is not True:raise ValueError('exact_backup')
        source=saved/MODULE;old,new=NEW,OLD
    else:
        for name,count,owner in (('test_receipt.json',56,'ix-trading-v4-manager-1'),('test_receipt_feed.json',24,FEED)):
            raw=subprocess.check_output(['docker','exec',owner,'cat',str(STAGE/name)])
            tested=json.loads(raw)
            if tested['tests']!=count or tested['skipped'] or tested['tested_module_sha256']!=NEW:raise ValueError('production_image_test_receipt')
            (STAGE/name).write_bytes(raw)
    if sha(target)!=old or sha(source)!=new:raise ValueError('code_drift')
    if any(sha(ROOT/n)!=v for n,v in PINS.items()):raise ValueError('source_or_settings_drift')
    py_compile.compile(str(source),doraise=True)
    settings=json.loads((ROOT/'execution_layer_v4/config/settings.json').read_bytes())
    if settings.get('base_url')!='https://demo-fapi.binance.com' or settings.get('recv_window')!=60000:raise ValueError('existing_demo_settings')
    now=time.time_ns()//1000000
    if not 30000<now%300000<240000:raise ValueError('outside_idle_reload_window')
    state=json.loads((ROOT/'research_lab/runtime/entry_v2_coverage/status.json').read_bytes())
    if (not 0<=now-state['generated_at_ms']<15000 or state['market_scheduler']['pending']
            or state['market_scheduler']['inflight'] or state['audit']['uncommitted_rows']):raise ValueError('feed_not_fresh_idle')
    checkpoint=ROOT/'research_lab/runtime/entry_v2_coverage/history_checkpoint.json'
    if not checkpoint.exists() or checkpoint.stat().st_size<1000:raise ValueError('history_checkpoint_missing')
    protected={n:container(n) for n in PROTECTED}
    if any(s['Status']!='running' or s['Restarting'] for s in protected.values()):raise ValueError('protected_container_not_running')
    proof=dict(applied=False,old_sha256=old,new_sha256=new,rollback=bool(args.rollback),
        protected_containers_before=protected,feed_before=container(FEED),unchanged_pins=PINS,
        configured_receive_window_ms=60000,original_signal_ttl_ms=15000,extra_retry_added=False,
        orders_sent_by_deployer=0,checkpoint_bytes=checkpoint.stat().st_size)
    if not args.apply:print(json.dumps(proof));return
    backup=ROOT/'backups'/('commission_receive_window_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    saved=backup/MODULE;saved.parent.mkdir(parents=True);shutil.copy2(target,saved)
    if sha(target)!=old or any(sha(ROOT/n)!=v for n,v in PINS.items()):raise ValueError('prewrite_drift')
    pending=target.with_name(target.name+'.commission_window_pending')
    if pending.exists():raise ValueError('pending_collision')
    shutil.copy2(source,pending);stat=target.stat();os.chown(pending,stat.st_uid,stat.st_gid);pending.replace(target)
    proof.update(applied=True,applied_at_ms=time.time_ns()//1000000,backup=str(backup),feed_restart_completed=False)
    receipt=backup/'deployment.json';receipt.write_text(json.dumps(proof,sort_keys=True,indent=2))
    subprocess.run(['docker','restart','--time','25',FEED],check=True,timeout=50,capture_output=True)
    after={n:container(n) for n in PROTECTED}
    proof.update(feed_after=container(FEED),protected_containers_after=after,feed_restart_completed=True)
    receipt.write_text(json.dumps(proof,sort_keys=True,indent=2))
    if protected!=after:raise ValueError('protected_container_changed')
    print(json.dumps(proof))


if __name__=='__main__':main()
