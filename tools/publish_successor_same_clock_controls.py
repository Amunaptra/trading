"""Cold whole-cohort seal; no admission/risk/order promotion."""
import json
from pathlib import Path
import shutil
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.publish_successor_context_followup_pack import sha,immutable_copy
from tools.publish_successor_full_docs import main as publish_docs


def main():
    native='c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224'
    if sha(ROOT/'research_lab/cpc_successor_v1/entry_window_v2.py')!=native:raise ValueError('native_drift')
    result='successor_same_clock_control_analysis_20261013_v2.json'
    local='successor_same_clock_control_analysis_20261013_local_v2.json'
    capture='successor_same_clock_controls_20261013_v1.json'
    if sha(STAGE/result)!='cbf6b7694e7591103df01809c2fcab24bb434062e03658d6e1cd5eab942c34ef' or (STAGE/result).read_bytes()!=(STAGE/local).read_bytes():
        raise ValueError('whole_platform_result_pin')
    r=json.loads((STAGE/result).read_bytes())
    if r['source_sha256']!=sha(STAGE/capture) or r['implementation_sha256']!=sha(STAGE/'tools/analyze_successor_same_clock_controls.py'):
        raise ValueError('tested_source_pin')
    if (r['exact_pattern_pairs'],r['side_arms'],r['matched_owners'],r['eligible_cash_closures'])!=(2088,4176,7,7):raise ValueError('whole_cohort_required')
    if r['economic_cure'] or r['source_time_selection_used_outcome']:raise ValueError('authority_or_selection')
    review='successor_same_clock_controls_review_20261013.md'
    names=[result,local,capture,review]
    names += ['tools/'+n for n in ('capture_successor_same_clock_controls.py','analyze_successor_same_clock_controls.py',
        'test_successor_same_clock_controls.py','run_successor_latest_cash_stage.py','publish_successor_same_clock_controls.py',
        'analyze_successor_latest_cash_execution.py','successor_entry_cash_identity.py','analyze_successor_current_loss_delta.py')]
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-13/same_clock_controls_pack_v1'
    hashes={n:sha(STAGE/n) for n in names}
    for n in names:immutable_copy(STAGE/n,pack/n)
    body=(json.dumps(dict(files=hashes,native_sha256=native,runtime_authority='NONE',economic_cure='OPEN',
        financial_changes=0,history_absence_not_inferred=True),sort_keys=True,indent=2)+'\n').encode()
    target=pack/'manifest.json'
    if target.exists():
        if target.read_bytes()!=body:raise ValueError('manifest_collision')
    else:
        with target.open('xb') as f:f.write(body)
    for n in (result,review):immutable_copy(pack/n,ROOT/'research_lab/reports'/n)
    for src,dest in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['ops','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()
