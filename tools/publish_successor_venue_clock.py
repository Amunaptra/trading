"""Seal both resolutions and unknowns; publish backed-up ops notes only."""
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_public_demo_clock_20261016')


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def copy_new(source,target):
    data=source.read_bytes()
    if target.exists():
        if target.read_bytes()!=data:
            raise ValueError('immutable_collision:'+str(target))
    else:
        target.parent.mkdir(parents=True,exist_ok=True)
        with target.open('xb') as out:
            out.write(data)


def main():
    parent=ROOT/'data_lake/research/successor_cash_contract_20261016_v1'
    input_hashes=dict(snapshot=sha(parent/'successor_current_loss_delta_20261016T1350_v1.json'),
                      cohort=sha(parent/'successor_fresh_closure_attribution_20261016T1350_v2.json'))
    resolutions=[('observations_v1.json','PublicDemoSameClockDiagnosticV1.md','collect_successor_same_clock_public',
                  'successor_public_demo_same_clock_20261016_v1.json','analyze_successor_same_clock_public',
                  'successor_public_demo_same_clock_independent_20261016_v1.json','verify_successor_same_clock_bounds'),
                 ('seconds_observations_v1.json','PublicDemoSecondClockDiagnosticV1.md','collect_successor_same_second_public',
                  'successor_public_demo_same_second_20261016_v1.json','analyze_successor_same_second_public',
                  'successor_public_demo_same_second_independent_20261016_v1.json','verify_successor_same_second_bounds')]
    report='successor_public_demo_clock_review_20261016.md'
    names=[report,'successor_agt_public_price_minutes_20261016_v1.json','run_successor_venue_clock_stage.py','publish_successor_venue_clock.py']
    modules=['test_successor_same_clock_public','test_successor_same_second_public']
    for observation,protocol,collector,result,analyzer,check,verifier in resolutions:
        o=json.loads((STAGE/observation).read_bytes());r=json.loads((STAGE/result).read_bytes());v=json.loads((STAGE/check).read_bytes())
        if o['state']!='COMPLETE' or any(o['input_sha256'][k]!=x for k,x in input_hashes.items()):
            raise ValueError('complete_frozen_input_chain')
        if o['input_sha256']['protocol']!=sha(STAGE/protocol) or o['implementation_sha256']!=sha(STAGE/'tools'/(collector+'.py')):
            raise ValueError('collection_protocol_identity')
        if r['implementation_sha256']!=sha(STAGE/'tools'/(analyzer+'.py')) or r['protocol_sha256']!=sha(STAGE/protocol):
            raise ValueError('analysis_identity')
        if v['implementation_sha256']!=sha(STAGE/'tools'/(verifier+'.py')) or v['input_sha256']['result']!=sha(STAGE/result):
            raise ValueError('independent_verification_identity')
        key='seconds' if observation.startswith('seconds') else 'observations'
        if r['input_sha256'][key]!=sha(STAGE/observation) or v['input_sha256']['observations']!=sha(STAGE/observation):
            raise ValueError('observation_identity')
        if any(r['input_sha256'][k]!=x or v['input_sha256'][k]!=x for k,x in input_hashes.items()):
            raise ValueError('result_parent_identity')
        names.extend([observation,protocol,result,check]);modules.extend([collector,analyzer,verifier])
    files={n:STAGE/n for n in names}
    files.update({'tools/'+n+'.py':STAGE/'tools'/(n+'.py') for n in modules})
    pack=ROOT/'data_lake/research/successor_public_demo_clock_20261016_v1'
    for n,p in files.items():
        copy_new(p,pack/n)
    body=json.dumps(dict(files={n:sha(p) for n,p in files.items()},parent_pack=str(parent),parent_manifest_sha256=sha(parent/'manifest.json'),
        tests_each_host=15,full_parsed_local_nas_parity=True,second_case_known=13,second_case_unknown=15,
        exact_public_fills_or_strategy_simulated=False,live_changes=0,financial_writes=0),sort_keys=True,indent=2)+'\n'
    pending=STAGE/'manifest.json'
    if pending.exists() and pending.read_text()!=body:
        raise ValueError('manifest_collision')
    if not pending.exists():
        with pending.open('x') as out:
            out.write(body)
    copy_new(pending,pack/'manifest.json');copy_new(STAGE/report,ROOT/'research_lab/reports'/report)
    for protocol in [x[1] for x in resolutions]:
        copy_new(STAGE/protocol,ROOT/'docs/arch/cpc_successor_v1'/protocol)
    text=(STAGE/report).read_text()
    for tag,name in [('HANDOFF','docs/ops/CURRENT_PROJECT_HANDOFF.md'),('CHANGELOG','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        start,end='<!-- OPS_'+tag+'_BEGIN -->','<!-- OPS_'+tag+'_END -->'
        if text.count(start)!=1 or text.count(end)!=1:
            raise ValueError('single_ops_section')
        (Path('/tmp/successor_full_docs')/name).write_text('# Research update\n\n'+text.split(start)[1].split(end)[0].strip()+'\n')
    sys.path.insert(0,str(ROOT))
    from tools.publish_successor_full_docs import main as publish
    sys.argv=['publish','--ops-only'];publish();print('sealed='+str(pack))


if __name__=='__main__':
    main()
