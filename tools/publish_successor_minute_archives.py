"""Cold evidence index only; no Collector or execution schema/timeframe promotion."""
import json
from pathlib import Path
import shutil
import sys
sys.path.insert(0,'/mnt/SlotEng/Project/trading')
import tools
tools.__path__=['/tmp/successor_impulse_origin_20261010/tools',*tools.__path__]
from tools.publish_successor_context_followup_pack import sha,immutable_copy
from tools.publish_successor_full_docs import main as publish_docs

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')


def main():
    native=ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py'
    native_pin='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    manifest='successor_minute_download_manifest_20261012_v1.json'
    v2='successor_minute_alignment_20261012_v2.json';v3='successor_minute_alignment_20261012_v3.json'
    contract='successor_minute_onset_contract_20261012.md';report='successor_minute_archive_review_20261012.md'
    pins={manifest:'ec1e4f034606dc2900c5b46be3d85f91bf82997da4ed3f2baf2d3a59374c62fa',
        v2:'dbce0a8f0adc3b6755e6436d2b563a667e65b067976e25f85b5228d3d5a1560c',
        v3:'ac3d2d6690d86bfb5f378e990389f8ec10859f9c533f5cb59e451a50b7e9e66b'}
    if sha(native)!=native_pin:raise ValueError('native_drift')
    for n,p in pins.items():
        if sha(STAGE/n)!=p:raise ValueError('pin:'+n)
    downloaded=json.loads((STAGE/manifest).read_bytes());aligned=json.loads((STAGE/v3).read_bytes())
    if downloaded['state']!='COMPLETE' or len(downloaded['files'])!=120 or aligned['minute_rows']!=5256000:
        raise ValueError('complete_scope')
    for entry in downloaded['files'].values():
        path=Path(entry['path'])
        if not path.is_relative_to(ROOT/'data_lake/raw/binance_um/monthly/klines') or sha(path)!=entry['sha256']:
            raise ValueError('raw_archive_drift')
    conflicts=[d for f in aligned['files'] for d in f['conflict_details']]
    if len(conflicts)!=7 or any(set(d['changes'])!={'open'} for d in conflicts):raise ValueError('conflict_proof')
    names=(*pins,contract,report,'tools/download_successor_minute_archives.py',
        'tools/test_successor_minute_download.py','tools/verify_successor_minute_archives.py',
        'tools/test_successor_minute_alignment.py','tools/normalize_successor_minute_alignment_counts.py')
    hashes={n:sha(STAGE/n) for n in names}
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-12/minute_archive_pack_v1'
    for n in names:immutable_copy(STAGE/n,pack/n)
    payload=(json.dumps(dict(files=hashes,raw_archives=downloaded['files'],native_sha256=native_pin,
        runtime_authority='NONE',economic_cure='OPEN'),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for n in names:
        if sha(pack/n)!=hashes[n]:raise ValueError('packet_mismatch')
    for n in (*pins,contract,report):immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    if sha(native)!=native_pin:raise ValueError('native_changed')
    for src,dest in (('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
        ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')):
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs()
    print('verified_cold_packet='+str(pack))


if __name__=='__main__':main()
