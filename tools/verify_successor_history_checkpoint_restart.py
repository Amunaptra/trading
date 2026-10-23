"""Controlled source-only warm restart; no synthetic order or financial restart.

This is NOT an in-flight financial-process kill test. Existing V4 management
continues while new admission is temporarily paused with the existing lock.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import time

from tools import deploy_successor_history_checkpoint as deployment
from research_lab.cpc_successor_v1.history_checkpoint_v2 import read_checkpoint

FIVE=300000


def preflight(source, *, at_ms):
    if (not 25000<=at_ms%FIVE<FIVE-100000
            or not 0<=at_ms-source.get('generated_at_ms',0)<=20000
            or not source.get('connected') or not source.get('subscription_acknowledged')
            or not source.get('history_checkpoint',{}).get('saved_symbols',0)):
        raise ValueError('checkpoint_restart_requires_fresh_saved_cache_and_safe_boundary_window')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--installed-backup',required=True,type=Path)
    options=parser.parse_args()
    root=deployment.ROOT
    parent=options.installed_backup
    if parent.resolve().parent!=root/'backups':raise ValueError('exact_checkpoint_install_required')
    proof=deployment.validate_installed(parent)
    at=int(time.time()*1000)
    status_path=root/'research_lab/runtime/entry_v2_coverage/status.json'
    before=deployment.load(status_path);preflight(before,at_ms=at)
    contract=dict(as_of_ms=at,membership_sha256=before['membership_sha256'],
        entry_policy_sha256=before['entry_policy_sha256'],feed_policy_sha256=before['policy_sha256'],
        retained_bars=24)
    cache_path=root/'research_lab/runtime/entry_v2_coverage/history_checkpoint.json'
    cache=read_checkpoint(cache_path,**contract)
    latest=at//FIVE*FIVE-1
    if not cache['histories'] or any(rows[-1]['close_time']!=latest for rows in cache['histories'].values()):
        raise ValueError('checkpoint_restart_requires_current_history_not_stale_cache')
    name='successor_history_checkpoint_restart_probe_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup=root/'backups'/name;backup.mkdir(mode=0o700)
    # Reuse the proven installed source generation, not a second installation.
    shutil.copy2(parent/'proof.json',backup/'proof.json')
    deployment.atomic(backup/'activation.json',deployment.load(root/deployment.POLICY))
    deployment.atomic(backup/'probe-origin.json',dict(installed_parent=str(parent),
        initial_source_started_at_ms=before['started_at_ms'],before_saved_symbols=len(cache['histories']),
        before_saved_at_ms=cache['saved_at_ms'],tests_reused_not_rerun=proof['tests']))
    print(json.dumps(dict(probe_backup=str(backup),state='SOURCE_RESTART_REQUESTED')),flush=True)
    # Intent saved by refresh BEFORE the one restart. If observation fails,
    # resume with deployment.observe against this exact backup; never rerun
    # this probe to hide a timeout or cleanup uncertainty.
    deployment.refresh(backup)
    after=deployment.load(status_path)
    observed=after.get('history_checkpoint') or {}
    after_cache=read_checkpoint(cache_path,**dict(contract,as_of_ms=int(time.time()*1000)))
    unchanged=all(after_cache['histories'].get(symbol)==rows for symbol,rows in cache['histories'].items())
    admission=after['admission']['counters']
    checks=dict(new_source_process=after['started_at_ms']>before['started_at_ms'],
        history_loaded=observed.get('state')=='RESTORED' and observed.get('restored_symbols',0)>=len(cache['histories']),
        core_restored_count=admission.get('history_restored_from_checkpoint')==observed.get('restored_symbols'),
        no_cached_close_scheduled=admission.get('live_closes_scheduled',0)==0,
        original_receipts_preserved=unchanged,
        original_activation_restored=deployment.load(root/deployment.POLICY)==deployment.load(backup/'activation.json'),
        original_membership_retained=after['membership_sha256']==before['membership_sha256'])
    result=dict(at_utc=datetime.now(timezone.utc).isoformat(),passed=all(checks.values()),checks=checks,
        installed_parent=str(parent),probe_backup=str(backup),history_checkpoint=observed,
        cached_symbols_before=len(cache['histories']),admission=after['admission'],
        source_only_container=deployment.FEED,financial_services_restarted=False,
        exchange_writes_by_probe=0,hard_financial_crash_test=False,
        consumer_full_stability_accepted=False)
    report=root/'research_lab/reports'/(name+'.json');deployment.atomic(report,result)
    deployment.atomic(backup/'result.json',result)
    print(json.dumps(dict(report=str(report),passed=result['passed'],checks=checks,
        history_checkpoint=observed)),flush=True)
    if not result['passed']:raise SystemExit(1)


if __name__=='__main__':main()
