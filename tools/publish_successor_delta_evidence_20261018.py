"""Publish only new cold cohort evidence and backed-up operational notes."""
from datetime import datetime,timezone
import importlib.util
import json
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_post_clock_delta_20261018')
PACK=ROOT/'data_lake/research/successor_post_clock_delta_20261018_v1'
SECTION='''## 2026-10-18 — Current engine: five NEW closes, both new stops traced

Read research_lab/reports/successor_post_clock_delta_review_20261018.md.
Frozen capture21:05:43UTC Oct17:16owners=13CLOSED/2FILLED/1EXPIRED_UNSENT.
Prior8cash/eligibility unchanged; new5net+6.29982057 excludingfunding,
3positive/2stops(AGTshort-1.68882281,USlong-0.90859453). Complete13net+5.80128293,
clean12+3.41681014; oldincidentDUSK+2.38447279 remains excluded. Not causalrepair
or longrunedge proof. Both newstops freshquoted, originalSLTP/ownedexitcash
verified; Publicclosedbase reentry before Demoexit. WinningEPICshort also
reenters thenTP+4.88972880; no universalreentryexit/gate justified. No newPriceAPI.
All5new originalsource predicates and Publicpre-exit paths recovered;22local/
22NAS tests, fullparsedparity,10exactbytepointersverified. No financial/source/
runtime/config/Collector/orderchange orrestart; policy/code pins unchanged.
ExpiredAGT is DIFFERENT candidate,knownunsent/noentrywrite. OpenUSELESS/BAT have
no inventedfinaloutcomes; no current signedexchange/exposurecheck claimed.
Coldpacket successor_post_clock_delta_20261018_v1; sourceeconomicremedy OPEN.
Backup: {backup}.'''


def main():
    spec=importlib.util.spec_from_file_location('guard','/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py')
    guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard);guard.guards()
    proof=json.loads((STAGE/'verification_v1.json').read_text())
    if proof['tests_passed']!=22 or not proof['complete_parsed_cash_source_path_parity'] or proof['source_economic_cure_established']:
        raise ValueError('full_verified_unqualified_evidence_required')
    for name,pin in proof['files'].items():
        if guard.sha(STAGE/name)!=pin:raise ValueError('evidence_changed')
    policy=ROOT/'execution_layer_v4/config/successor_evaluation_v2.json'
    if guard.sha(policy)!=proof['evaluation_policy_sha256']:raise ValueError('policy_drift')
    files={}
    for name in (*proof['files'],'verification_v1.json','baseline.json'):
        files[str((PACK/name).relative_to(ROOT))]=guard.immutable_copy(STAGE/name,PACK/name)
    for path in (STAGE/'tools').glob('*.py'):
        dest=PACK/'code'/path.name;files[str(dest.relative_to(ROOT))]=guard.immutable_copy(path,dest)
    report='research_lab/reports/successor_post_clock_delta_review_20261018.md'
    files[report]=guard.immutable_copy(STAGE/'report.md',ROOT/report)
    backup=ROOT/('backups/successor_post_clock_delta_docs_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir(parents=True,exist_ok=False);section=SECTION.format(backup=backup.name)
    for name in ('docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md'):
        dest=ROOT/name;before=dest.read_bytes();text=before.decode('utf-8-sig')
        if SECTION.splitlines()[0] in text:raise ValueError('section_exists')
        guard.immutable_copy(dest,backup/name)
        head,tail=text.split('\n',1);pending=dest.with_name(dest.name+'.postclock-delta-doc-stage')
        pending.write_text(head+'\n\n'+section+'\n\n'+tail.lstrip('\r\n'),encoding='utf-8')
        if dest.read_bytes()!=before:raise ValueError('concurrent_doc_change')
        pending.replace(dest);files[name]=guard.sha(dest)
    guard.guards()
    if guard.sha(policy)!=proof['evaluation_policy_sha256']:raise ValueError('policy_changed')
    receipt=dict(files=files,backup=str(backup),financial_runtime_unchanged=True,economic_cure_established=False)
    with (backup/'publication.json').open('x') as stream:json.dump(receipt,stream,indent=2)
    print(json.dumps(dict(backup=str(backup),files=len(files),financial_runtime_unchanged=True,economic_cure_established=False)))


if __name__=='__main__':main()
