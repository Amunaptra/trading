"""Seal research artifacts; merge only backed-up operating-document sections."""
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/weekly_relative_strength_20261016')
FILES={
 'weekly_relative_strength_inventory_20261016_v1.json':'research_lab/reports/weekly_relative_strength_inventory_20261016_v1.json',
 'weekly_relative_strength_readiness_20261016.md':'research_lab/reports/weekly_relative_strength_readiness_20261016.md',
 'WeeklyRelativeStrengthResearchContractV1.md':'docs/arch/strategy_acquisition_v1/WeeklyRelativeStrengthResearchContractV1.md',
 'inventory_weekly_relative_strength_inputs.py':None,
 'test_weekly_relative_strength_inventory.py':None,
 'publish_weekly_relative_strength_readiness.py':None,
}


def copy_new(source,target):
    body=source.read_bytes()
    if target.exists():
        if target.read_bytes()!=body:raise ValueError('immutable_collision:'+str(target))
        return
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open('xb') as stream:stream.write(body)


def main():
    inventory=json.loads((STAGE/next(iter(FILES))).read_bytes())
    if inventory['runtime_authority']!='NONE' or inventory['outcome_prices_or_returns_evaluated']:
        raise ValueError('research_inventory_only')
    if inventory['implementation_sha256']!=hashlib.sha256((STAGE/'inventory_weekly_relative_strength_inputs.py').read_bytes()).hexdigest():
        raise ValueError('implementation_identity')
    pack=ROOT/'data_lake/research/weekly_relative_strength_v1/readiness_20261016'
    hashes={}
    for name,dest in FILES.items():
        source=STAGE/name;copy_new(source,pack/name)
        hashes[name]=hashlib.sha256(source.read_bytes()).hexdigest()
        if dest:copy_new(source,ROOT/dest)
    manifest=pack/'manifest.json'
    body=(json.dumps(dict(files=hashes,tests_nas=7,financial_writes=0,runtime_changes=0),sort_keys=True,indent=2)+'\n').encode()
    if manifest.exists():
        if manifest.read_bytes()!=body:raise ValueError('manifest_collision')
    else:
        with manifest.open('xb') as stream:stream.write(body)
    report=(STAGE/'weekly_relative_strength_readiness_20261016.md').read_text()
    for tag,dest in [('HANDOFF','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        begin='<!-- OPS_'+tag+'_BEGIN -->';end='<!-- OPS_'+tag+'_END -->'
        if report.count(begin)!=1 or report.count(end)!=1:raise ValueError('single_ops_section')
        target=Path('/tmp/successor_full_docs')/dest;target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text('# Research update\n\n'+report.split(begin)[1].split(end)[0].strip()+'\n')
    sys.path.insert(0,str(ROOT))
    from tools.publish_successor_full_docs import main as publish
    sys.argv=['publish','--ops-only'];publish()
    print('sealed='+str(pack))


if __name__=='__main__':main()
