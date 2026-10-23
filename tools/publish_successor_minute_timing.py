"""Immutable cold timing evidence plus backed-up ops sections, no live code."""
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
    pin='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(native)!=pin:raise ValueError('native_drift')
    directory=STAGE/'minute_timing_20261012_v1';manifest=json.loads((directory/'manifest.json').read_bytes())
    if sha(directory/'manifest.json')!='cd340fa15974bb35b4a9a2165bce68802374be12cfc4df4a76687f79c0bf6b62':raise ValueError('manifest_pin')
    summary='successor_minute_timing_summary_20261012_v1.json'
    proof='successor_minute_timing_verified_20261012_v1.json'
    if sha(STAGE/summary)!='a79cd2aada6cec4b6cf84080eaed8773ff60844b09f671e8952b19e7f4c1e1d1':raise ValueError('summary_pin')
    verified=json.loads((STAGE/proof).read_bytes())
    if verified['arms']!=143220 or verified['plans']!=16079 or verified['sealed_output_identity_and_arithmetic']!='PASS':raise ValueError('proof_scope')
    names=[summary,proof,'successor_minute_timing_contract_20261012.md','successor_minute_timing_review_20261012.md',
        'tools/analyze_successor_minute_timing.py','tools/test_successor_minute_timing.py',
        'tools/summarize_successor_minute_timing.py','tools/test_successor_minute_timing_summary.py',
        'tools/verify_successor_minute_timing_outputs.py','tools/run_successor_minute_timing_stage.py',
        'tools/run_successor_minute_summary_tests_stage.py','tools/publish_successor_minute_timing.py']
    paths={n:STAGE/n for n in names};paths['results/manifest.json']=directory/'manifest.json'
    for item in manifest['results']:
        source=directory/(item['symbol']+'.json')
        if sha(source)!=item['sha256']:raise ValueError('symbol_pin')
        paths['results/'+source.name]=source
    if len(manifest['results'])!=10 or not manifest['all_symbols_complete']:raise ValueError('complete_scope')
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-12/minute_timing_pack_v1'
    hashes={n:sha(p) for n,p in paths.items()}
    for n,p in paths.items():immutable_copy(p,pack/n)
    payload=(json.dumps(dict(files=hashes,native_sha256=pin,runtime_authority='NONE',economic_cure='OPEN'),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as out:out.write(payload)
    for n,h in hashes.items():
        if sha(pack/n)!=h:raise ValueError('packet_verify')
    for n in (summary,proof,'successor_minute_timing_contract_20261012.md','successor_minute_timing_review_20261012.md'):
        immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    if sha(native)!=pin:raise ValueError('native_changed')
    for src,dest in (('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),
        ('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')):
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs()
    print('verified_cold_packet='+str(pack))


if __name__=='__main__':main()
