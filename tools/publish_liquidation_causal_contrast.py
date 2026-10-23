"""Immutable cold pack plus backed-up ops sections, never runtime deployment."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/liquidation_causal_contrast_20261016')


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def copy_new(source, dest):
    body = source.read_bytes()
    if dest.exists():
        if dest.read_bytes() != body:
            raise ValueError('immutable_collision:' + str(dest))
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open('xb') as stream:
            stream.write(body)


def main():
    facts = 'liquidation_causal_contrast_facts_20261016_v1.json'
    prices = 'liquidation_causal_contrast_prices_20261016_v1.json'
    outcomes = 'liquidation_causal_contrast_outcomes_20261016_v1.json'
    check = 'liquidation_causal_contrast_independent_check_20261016_v1.json'
    report = 'liquidation_causal_contrast_review_20261016.md'
    protocol = 'LiquidationCausalContrastPreanalysisV1.md'
    f, p, o, c = [json.loads((STAGE/n).read_bytes()) for n in (facts, prices, outcomes, check)]
    if o['facts_sha256'] != sha(STAGE/facts) or o['price_manifest_sha256'] != sha(STAGE/prices) or c['outcome_sha256'] != sha(STAGE/outcomes):
        raise ValueError('outcome_chain')
    if any(x['protocol_sha256'] != sha(STAGE/protocol) for x in (f,p,o)):
        raise ValueError('protocol_identity')
    modules = ['build_liquidation_causal_contrast_facts', 'acquire_liquidation_contrast_prices',
               'evaluate_liquidation_causal_contrast', 'verify_liquidation_causal_contrast_outcomes']
    for data, module in zip((f,p,o,c), modules):
        if data['implementation_sha256'] != sha(STAGE/(module+'.py')):
            raise ValueError('implementation_identity')
    for name, digest in {**o['price_file_sha256'], **o['funding_file_sha256']}.items():
        if sha(Path(name)) != digest:
            raise ValueError('valuation_source_drift')
    names = [facts, prices, outcomes, check, report, protocol,
             *[n+'.py' for n in modules], 'test_liquidation_causal_contrast_facts.py',
             'test_liquidation_contrast_prices.py', 'test_liquidation_causal_contrast_outcomes.py',
             'publish_liquidation_causal_contrast.py']
    pack = ROOT/'data_lake/research/liquidation_forward_measurement_v2/contrast_20261016_v1'
    for n in names:
        copy_new(STAGE/n, pack/n)
    manifest = dict(files={n: sha(STAGE/n) for n in names}, tests_each_host=15,
                    economic_qualification=False, funding_completeness_verified=False,
                    runtime_changes=0, financial_writes=0)
    pending = STAGE/'manifest.json'
    content = json.dumps(manifest, sort_keys=True, indent=2)+'\n'
    if pending.exists() and pending.read_text() != content:
        raise ValueError('manifest_collision')
    if not pending.exists():
        with pending.open('x') as stream:
            stream.write(content)
    copy_new(pending, pack/'manifest.json')
    copy_new(STAGE/report, ROOT/'research_lab/reports'/report)
    copy_new(STAGE/protocol, ROOT/'docs/arch/alpha_program_v1'/protocol)
    text = (STAGE/report).read_text()
    for tag, name in [('HANDOFF','docs/ops/CURRENT_PROJECT_HANDOFF.md'), ('CHANGELOG','CHANGELOG_AFTER_FULL_BACKUP.md')]:
        start, end = '<!-- OPS_'+tag+'_BEGIN -->', '<!-- OPS_'+tag+'_END -->'
        if text.count(start) != 1 or text.count(end) != 1:
            raise ValueError('single_ops_section')
        (Path('/tmp/successor_full_docs')/name).write_text('# Research update\n\n'+text.split(start)[1].split(end)[0].strip()+'\n')
    sys.path.insert(0, str(ROOT))
    from tools.publish_successor_full_docs import main as publish
    sys.argv = ['publish','--ops-only']; publish()
    print('sealed='+str(pack))


if __name__ == '__main__':
    main()
