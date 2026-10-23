"""Seal live fix/forensics and merge notes without further runtime changes."""
import json
from pathlib import Path
import shutil
import sys
ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
FIX=Path('/tmp/successor_commission_window_20261014')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.publish_successor_context_followup_pack import immutable_copy
from tools.publish_successor_full_docs import main as publish_docs
from tools.capture_successor_opportunity_cohort import file_sha


def main():
    pair=['successor_opportunity_stage_analysis_20261014_local_v2.json','successor_opportunity_stage_analysis_20261014_v2.json']
    a,b=[json.loads((STAGE/n).read_bytes()) for n in pair]
    if a!=b or a['groups']['ALL']['count']!=111 or a['groups']['MARKET_JOB_UNAVAILABLE']['exchange_codes']!={'-1021':7,'-1121':3}:
        raise ValueError('stage_parity_or_population')
    natural='commission_receive_window_live_proof_20261014_v2.json';health='commission_receive_window_live_proof_20261014_v5.json'
    proof=json.loads((STAGE/natural).read_bytes());status=json.loads((STAGE/health).read_bytes());deploy=proof['deployment']
    new='bf48f5b8c950a4772be79e5dc41fec1d52733b7b91d60004870973149694d926';module='research_lab/cpc_successor_v1/entry_market_capture_v2.py'
    if not proof['natural_reads'] or any(r['receive_window_ms']!=60000 for r in proof['natural_reads']):raise ValueError('natural_read_proof')
    if status['prior_verified_natural_proof']['sha256']!=file_sha(STAGE/natural):raise ValueError('prior_natural_proof_pin')
    if not deploy['applied'] or not deploy['feed_restart_completed'] or file_sha(ROOT/module)!=new:raise ValueError('live_module')
    for name,pin in deploy['unchanged_pins'].items():
        if file_sha(ROOT/name)!=pin:raise ValueError('unchanged_pin')
    backup=Path(deploy['backup'])
    if not backup.is_relative_to(ROOT/'backups') or file_sha(backup/module)!=deploy['old_sha256']:raise ValueError('original_backup')
    for name,count in (('test_receipt.json',56),('test_receipt_feed.json',24)):
        receipt=json.loads((FIX/name).read_bytes())
        if receipt['tests']!=count or receipt['skipped'] or receipt['tested_module_sha256']!=new:raise ValueError('image_tests')
    report='successor_market_stage_and_commission_fix_20261014.md'
    names=[*pair,'successor_opportunity_stages_20261014_v1.json',natural,health,report,
        *['tools/'+n+'.py' for n in ('capture_successor_opportunity_stages','analyze_successor_opportunity_stages',
            'test_successor_opportunity_stages','run_successor_joint_cash_stage','verify_commission_receive_window',
            'publish_successor_commission_window_pack')]]
    sources={n:STAGE/n for n in names}
    sources.update({module:FIX/module,
        'research_lab/cpc_successor_v1/tests/test_commission_receive_window.py':FIX/'research_lab/cpc_successor_v1/tests/test_commission_receive_window.py',
        'tools/deploy_commission_receive_window.py':FIX/'tools/deploy_commission_receive_window.py',
        'tools/run_commission_window_tests.py':FIX/'tools/run_commission_window_tests.py',
        'test_receipt.json':FIX/'test_receipt.json','test_receipt_feed.json':FIX/'test_receipt_feed.json',
        'backup_original/entry_market_capture_v2.py':backup/module,'deployment.json':backup/'deployment.json'})
    hashes={n:file_sha(p) for n,p in sources.items()}
    pack=ROOT/'data_lake/cpc_successor/research/unselected_formation/2026-10-14/commission_window_pack_v1'
    for name,path in sources.items():immutable_copy(path,pack/name)
    payload=json.dumps(dict(files=hashes,live_fix_applied=True,full_stage_parity=True,stage_tests_each_host=6,
        broad_tests_windows_and_v4_image=56,actual_feed_image_tests=24,economic_cure=False),sort_keys=True,indent=2)+'\n'
    target=pack/'manifest.json'
    if target.exists():
        if target.read_text()!=payload:raise ValueError('manifest_collision')
    else:
        with target.open('x') as f:f.write(payload)
    immutable_copy(STAGE/report,ROOT/'research_lab/reports'/report)
    for src,dst in [('CURRENT_PROJECT_HANDOFF.md','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG_AFTER_FULL_BACKUP.md','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        target=Path('/tmp/successor_full_docs')/dst;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(STAGE/src,target)
    sys.argv=['publish','--ops-only'];publish_docs();print('sealed='+str(pack))


if __name__=='__main__':main()
