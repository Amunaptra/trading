"""Immutable cold evidence and merge-only docs, not a trading deploy."""
from datetime import datetime,timezone
import importlib.util
import json
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_public_mark_basis_20261017')


def main():
    spec=importlib.util.spec_from_file_location('guard','/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py')
    guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard);guard.guards()
    proof=json.loads((STAGE/'replay_proof_v1.json').read_text())
    if not (proof['tests_passed']==11 and proof['public_full_parsed_parity'] and proof['A_full_parsed_parity']
            and proof['original_consumer_pid_identity_matches'] and proof['financial_pins_unchanged']):raise ValueError('verified_proof_required')
    packet=ROOT/'data_lake/research/successor_post_clock_epoch_20261017_v1'
    mapping={}
    names=['public_mark_observations_v1.json','public_mark_analysis_v1.json','a_demo_mark_observations_v1.json',
           'a_mark_discrepancy_analysis_v1.json','a_mark_discrepancy_analysis_v2.json']
    for name in names:mapping[STAGE/'data_lake/research/successor_post_clock_epoch_20261017_v1'/name]=packet/name
    mapping[STAGE/'a_demo_mark_transport_v2.json']=packet/'a_demo_mark_transport_v2.json'
    mapping[STAGE/'replay_proof_v1.json']=packet/'mark_basis_replay_proof_v1.json'
    for path in (STAGE/'tools').glob('*.py'):
        mapping[path]=packet/'mark_basis_20261017/code'/path.name
    for name in ('collect_successor_a_mark_transport_v2_20261017.py','publish_successor_public_mark_basis_20261017.py'):
        mapping[STAGE/name]=packet/'mark_basis_20261017/code'/name
    for name in ('PostClockPublicMarkBasisDiagnosticV1.md','AProtectiveMarkDiscrepancyDiagnosticV1.md','AProtectiveMarkDiscrepancyTransportV2.md'):
        source=STAGE/'docs/arch/cpc_successor_v1'/name
        mapping[source]=ROOT/'docs/arch/cpc_successor_v1'/name
        mapping[source]=ROOT/'docs/arch/cpc_successor_v1'/name
    report='research_lab/reports/successor_post_clock_mark_basis_review_20261017.md'
    mapping[STAGE/'report.md']=ROOT/report
    files={str(dest.relative_to(ROOT)):guard.immutable_copy(source,dest) for source,dest in mapping.items()}
    backup=ROOT/('backups/successor_public_mark_docs_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir(parents=True,exist_ok=False)
    section='''## 2026-10-17 — Public Mark basis and A's actual Demo venue path

Read research_lab/reports/successor_post_clock_mark_basis_review_20261017.md.
Fixed8Public Mark acquisition:267minutes/49shared5mcloses,0Last-vs-Mark original
stop-close classification disagreement. A's Public Mark DOES touch oldSL, but
actualDemo Mark's72minute overinclusive minimum.10869548 stays above ownedSL
.1086.4Public/0Demo complete pre-firstPL stop-reference touches; live sampledMAE
matches its Demo history minute. Not evidence of missed Demo protection, and
Demo winner is not automatically a Public economic winner. Preserve cash/labels.
8successfulunsignedPublicCLI+1failedDemoCLI+1explicitNASanonymousGET; exactHTTP
attemptcountunknown. Failure retained; no silent retry or base/profile switch.
11local/11NAS tests+fullparsedparity PASS. SamePID1099594/epoch1792235805417
inside manager, ACTIVE_DEMO/orders enabled/fresh984ms, financial pins unchanged.
Zero signed calls/order/config/source/Collector writes or restart. Cold evidence
and merged docs only. No newgate/exit/workingType/risk/policy or economic cure.
This completed price-basis diagnostic must not be repeated as new progress;
single-leg source economic qualification remains OPEN.'''
    for name in ('docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md'):
        dest=ROOT/name;before=dest.read_bytes();text=before.decode('utf-8-sig')
        if section.splitlines()[0] in text:raise ValueError('section_already_published')
        guard.immutable_copy(dest,backup/name)
        head,tail=text.split('\n',1);pending=dest.with_name(dest.name+'.mark-basis-doc-stage')
        pending.write_text(head+'\n\n'+section+'\n\n'+tail.lstrip('\r\n'),encoding='utf-8')
        if dest.read_bytes()!=before:raise ValueError('concurrent_doc_edit')
        pending.replace(dest);files[name]=guard.sha(dest)
    guard.guards()
    with (backup/'publication.json').open('x') as stream:json.dump(dict(files=files,financial_runtime_unchanged=True),stream,indent=2)
    print(json.dumps(dict(published_files=len(files),backup=str(backup),report=report,financial_runtime_unchanged=True)))


if __name__=='__main__':main()
