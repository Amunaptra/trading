"""Append-only evidence/report publication, never live strategy installation."""
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/successor_post_clock_sources_20261017')


def main():
    spec=importlib.util.spec_from_file_location('guard','/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py')
    guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard);guard.guards()
    proof=json.loads((STAGE/'proof_v2.json').read_text())
    if not (proof['tests_passed']==10 and proof['source_complete_parity'] and proof['public_path_complete_parity']
            and proof['original_consumer_pid_identity_matches'] and proof['financial_pins_unchanged']):
        raise ValueError('complete_proof_required')
    packet=ROOT/'data_lake/research/successor_post_clock_epoch_20261017_v1'
    mapping={STAGE/name:packet/name for name in ('original_sources_v1.json','public_paths_v1.json')}
    for name in ('source_analysis_v1.json','public_path_analysis_v1.json'):
        mapping[STAGE/'data_lake/research/successor_post_clock_epoch_20261017_v1'/name]=packet/name
    for version in (1,2):mapping[STAGE/('proof_v%d.json'%version)]=packet/('source_attribution_runtime_proof_v%d.json'%version)
    code=packet/'source_forensics_20261017/code'
    for source in (STAGE/'tools').glob('*.py'):mapping[source]=code/source.name
    for name in ('capture_successor_post_clock_sources_20261017.py',
                 'capture_successor_post_clock_sources_original_locator_v1.py',
                 'capture_successor_post_clock_public_paths_20261017.py',
                 'publish_successor_post_clock_source_review_20261017.py'):
        mapping[STAGE/name]=code/name
    mapping[STAGE/'successor_post_clock_sources_analysis_20261017.tar.gz']=packet/'source_forensics_20261017/first_stage_code.tar.gz'
    report='research_lab/reports/successor_post_clock_source_failure_review_20261017.md'
    mapping[STAGE/'report.md']=ROOT/report
    files={str(dest.relative_to(ROOT)):guard.immutable_copy(source,dest) for source,dest in mapping.items()}
    backup=ROOT/('backups/successor_post_clock_source_docs_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir(parents=True,exist_ok=False)
    section='''## 2026-10-17 — All eight source predicates and Public pre-exit paths reconstructed

Read research_lab/reports/successor_post_clock_source_failure_review_20261017.md.
Original source and outcome-path archives recovered for ALL8 post-final-clock
owners,4stop/2PL/2TP; exact price/receipt/hash/owner/geometry joins verified.
All8native predicates reproduce:7closed hourly-range crosses,1same-bar reclaim.
All4Demo stops also close back inside the frozen range in PUBLIC before exit.
Thus only stale quote/Demo execution cannot explain these four losses. One
positive Demo close(A) ALSO reenters; Public Last even closes beyond its original
stop while Demo later wins. Last/Public vs Mark/Demo distinction retained;
not proof of a missed protective order or an executable Public stop simulation.
No base-reentry exit, new cutoff, owner-veto or parameter promotion qualified.
10local/10NAS tests, full parsed source/path parity PASS. proof_v1 PID check used
host namespace and is not process-failure evidence; corrected proof_v2 checks
samePID1099594 inside manager, fresh302ms ACTIVE_DEMO/orders_enabled=true,
sameepoch1792235805417. Financial pins unchanged. Zero new exchange requests,
Collector/runtime/config/order writes or restart. Cold append-only packet only.
Keep single-leg scope. Economic source-root remedy remains OPEN.'''
    for name in ('docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md'):
        dest=ROOT/name;before=dest.read_bytes();text=before.decode('utf-8-sig')
        if section.splitlines()[0] in text:raise ValueError('section_already_published')
        guard.immutable_copy(dest,backup/name)
        head,tail=text.split('\n',1);pending=dest.with_name(dest.name+'.source-forensics-doc-stage')
        pending.write_text(head+'\n\n'+section+'\n\n'+tail.lstrip('\r\n'),encoding='utf-8')
        if dest.read_bytes()!=before:raise ValueError('concurrent_doc_edit')
        pending.replace(dest);files[name]=guard.sha(dest)
    guard.guards()
    with (backup/'publication.json').open('x') as stream:
        json.dump(dict(files=files,financial_runtime_unchanged=True,source_replacement_qualified=False),stream,sort_keys=True,indent=2)
    print(json.dumps(dict(published_files=len(files),backup=str(backup),report=report,financial_runtime_unchanged=True)))


if __name__=='__main__':main()
