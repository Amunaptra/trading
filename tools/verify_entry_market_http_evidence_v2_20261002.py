"""One-shot bounded verification; creates only a dated proof, no exchange calls."""
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time

ROOT=Path('/mnt/SlotEng/Project/trading')
BACKUP=ROOT/'backups/entry_market_http_evidence_v2_20261002T122615Z'
TARGET=ROOT/'research_lab/reports/cpc_successor_market_http_evidence_v2_live_20261002.json'
PILOT='ix-trading-entry-v2-feed-1'

def run(args):return subprocess.check_output(args,text=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    assert not TARGET.exists(),'proof_already_exists'
    old=json.loads((BACKUP/'before.json').read_text())
    installed=json.loads((BACKUP/'installed.json').read_text())
    docs=json.loads((BACKUP/'docs_installed.json').read_text())
    for p,h in {**old['dependencies'],**installed,**docs}.items():
        assert sha(ROOT/p)==h,'source_drift:'+p
    for n,start in old['starts'].items():
        if n!=PILOT:
            assert json.loads(run(['sudo','docker','inspect',n]))[0]['State']['StartedAt']==start,'protected_restart:'+n
    d=json.loads(run(['sudo','docker','inspect',PILOT]))[0]
    assert d['State']['Running'] and not d['State']['OOMKilled'] and d['RestartCount']==0
    h=d['HostConfig']
    assert h['Memory']==536870912 and h['NanoCpus']==1000000000 and h['PidsLimit']==64 and h['ReadonlyRootfs']
    allowed={'/srv/ai-server/trading/research_lab/runtime/entry_v2_pilot',
        '/srv/ai-server/trading/data_lake/cpc_successor/entry_v2_pilot'}
    assert {m['Destination'] for m in d['Mounts'] if m['RW']}<=allowed
    s=json.loads((ROOT/'research_lab/runtime/entry_v2_pilot/status.json').read_text())
    assert s['health_state']=='HEALTHY_SOURCE' and not s['health_reasons']
    assert 0<=time.time()*1000-s['generated_at_ms']<15000
    assert s['history_seeded_count']==12 and s['admission']['cached_bars']==288
    assert s['runtime_authority']==s['execution_authority']=='NONE'
    assert s['orders_enabled'] is False and s['eligible_for_execution'] is False and s['exchange_writes']==0
    paths=sorted((ROOT/'data_lake/cpc_successor/entry_v2_pilot').glob('date=*/events.jsonl'))
    assert 1<=len(paths)<=2 and sum(p.stat().st_size for p in paths)<=33554432
    previous=None;rows=0;current=[]
    for p in paths:
        with p.open() as stream:
            for line in stream:
                rows+=1;assert rows<=16384 and len(line)<=1048576
                row=json.loads(line);claim=row.pop('record_sha256')
                assert row['previous_record_sha256']==previous
                assert claim==hashlib.sha256(json.dumps(row,sort_keys=True,separators=(',',':'),
                    ensure_ascii=False,allow_nan=False).encode()).hexdigest()
                previous=claim
                if row['kind']=='PILOT_STARTED':current=[]
                current.append(row)
    closed=[r for r in current if r['kind']=='LIVE_CLOSED_RECEIPT']
    evaluations=[r for r in current if r['kind']=='PATTERN_EVALUATION']
    latest=max(s['last_close_time_by_symbol'].values())
    assert len({r['symbol'] for r in evaluations if r['close_time']==latest})==12
    probes=[]
    for symbol in ('eth','near'):
        p=ROOT/f'research_lab/runtime/entry_v2_pilot/cpc_successor_market_transport_probe_v2_{symbol}_20261002T1227.json'
        probe=json.loads(p.read_text());assert probe['status']=='READ_PAIR_VERIFIED' and probe['exchange_writes']==0
        counts=probe['market']['request_counts']
        assert counts['public_depth_get_attempts']==counts['demo_commission_get_attempts']==1
        probes.append(probe)
    report=dict(schema_version='CPCSuccessorMarketHttpEvidenceV2',verified_at_utc=datetime.now(timezone.utc).isoformat(),
        source_hashes=installed,docs_hashes=docs,dependencies_unchanged=True,protected_starts_unchanged=True,
        backup=str(BACKUP),exchange_writes=0,execution_authority='NONE',economic_validation=False,
        historical_http400_cause='UNKNOWN_OLD_ERROR_BODY_NOT_RETAINED',
        tests=dict(local_full=195,live_capture_full=195,restricted_pilot_focused=20),
        snapshot=s,pre_restart_snapshot=json.loads((BACKUP/'before_restart_status.json').read_text()),
        manual_read_probes=probes,
        docker=dict(started_at=d['State']['StartedAt'],restart_count=d['RestartCount'],oom_killed=False,
            stats=run(['sudo','docker','stats','--no-stream',PILOT,'--format','{{.MemUsage}} {{.CPUPerc}}']).strip()),
        audit=dict(hash_verified_rows=rows,last_hash=previous,current_generation_rows=len(current),
            current_generation_actual_closes=len(closed),current_generation_evaluations=len(evaluations),
            latest_close_symbols=12,
            latest_side_counts=dict(Counter(v['status'] for r in evaluations if r['close_time']==latest for v in r['results'].values()))),
        limitations=['MANUAL_READS_NOT_NATURAL_ENTRIES','OLD400_CAUSE_UNKNOWN','PILOT_NOT_FULL_UNIVERSE',
            'STARTUP_WARMING_AND_TRANSIENT_DNS_INCLUDED','NO_V4_ADMISSION_OR_ORDERS'])
    TARGET.write_text(json.dumps(report,indent=2,allow_nan=False))
    print(json.dumps({k:report[k] for k in ['verified_at_utc','protected_starts_unchanged','dependencies_unchanged','docker','audit','exchange_writes']}))

if __name__=='__main__':main()
