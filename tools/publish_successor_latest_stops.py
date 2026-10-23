"""Publish GET-only actual closure evidence; never install an execution rule."""
import json
from pathlib import Path
import shutil
import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
from tools.publish_successor_context_followup_pack import sha,immutable_copy
from tools.audit_successor_latest_stops import reconcile

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')


def main():
    native=ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py'
    native_pin='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    delta='successor_current_loss_delta_20261012T0105_v1.json'
    audit='successor_latest_stops_exchange_20261012_v2.json'
    proof='successor_latest_stops_verified_20261012_v1.json'
    report='successor_latest_stops_review_20261012.md'
    pins={delta:'1404945707f8806c277edaec3b5746d9505750deab0d067d7443cf03b395988c',
        audit:'fa4804c0475026d885a36c6a4da2c3e0dc023445d73cd3c50a59d0d7e1e623ce',
        proof:'0ba22688f56fa6a38b1b4027e07f631d20dffc1491c0f41e4bf618d21df71796'}
    if sha(native)!=native_pin:raise ValueError('native_drift')
    for n,p in pins.items():
        if sha(STAGE/n)!=p:raise ValueError('pin:'+n)
    frozen=json.loads((STAGE/delta).read_bytes());queried=json.loads((STAGE/audit).read_bytes())
    local=json.loads((STAGE/proof).read_bytes())
    rows={r['successor_candidate_id']:r for r in frozen['new_rows']}
    for r in queried['rows']:
        ev=r['read_evidence'];cid=r['candidate']
        actual=reconcile(rows[cid],frozen['new_owners'][cid],ev['orders'],ev['fills'],ev['algo'],ev['ledger_state'])
        if actual!={k:v for k,v in r.items() if k!='read_evidence'} or actual['passed'] is not True:
            raise ValueError('exchange_replay')
    if local['independent_local_replay'] is not True or local['whole_turn_signed_gets']!=20:
        raise ValueError('local_proof')
    names=(*pins,report,'successor_latest_stops_exchange_20261012_v1.json',
        'tools/capture_successor_current_loss_delta.py','tools/audit_successor_latest_stops.py',
        'tools/test_successor_latest_stops.py','tools/run_successor_latest_stops.py',
        'tools/verify_successor_latest_stops.py','tools/analyze_successor_current_loss_delta.py',
        'successor_same_asof_risk_204_20261011_v2.json','successor_current_loss_delta_20261011T2010_v2.json')
    hashes={n:sha(STAGE/n) for n in names}
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-12/latest_stops_pack_v1'
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,native_sha256=native_pin,runtime_authority='NONE',economic_cure='OPEN'),
        sort_keys=True,indent=2)+'\n').encode()
    manifest=pack/'manifest.json'
    if manifest.exists():
        if manifest.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with manifest.open('xb') as out:out.write(payload)
    for n in names:
        if sha(pack/n)!=hashes[n]:raise ValueError('packet_mismatch')
    for n in (*pins,report):immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    if sha(native)!=native_pin:raise ValueError('native_changed')
    for src,dest in (('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
        ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')):
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/src,target)
    from tools.publish_successor_full_docs import main as publish_docs
    sys.argv=['ops','--ops-only'];publish_docs()
    print('verified_cold_packet='+str(pack))


if __name__=='__main__':main()
