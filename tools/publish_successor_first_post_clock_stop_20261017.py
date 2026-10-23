"""Publish the new stopped owner and exact source trace, no financial mutation."""
from datetime import datetime,timezone
import importlib.util
import json
from pathlib import Path

stage=Path('/tmp/successor_first_post_clock_stop_20261017')
spec=importlib.util.spec_from_file_location('publication',Path('/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py'))
pub=importlib.util.module_from_spec(spec);spec.loader.exec_module(pub)
pub.guards()
local=json.loads((stage/'analysis_local_v1.json').read_bytes())
remote=json.loads((stage/'analysis_v1.json').read_bytes())
if local!=remote:raise ValueError('local_nas_analysis_must_match')
if not (stage/'nas_tests.log').read_text().strip().endswith('OK'):
    raise ValueError('nas_test_evidence_required')
pack=pub.ROOT/'data_lake/research/successor_first_post_clock_stop_20261017_v1'
mapping={stage/name:pack/name for name in ('owner_capture.json','original_source.json','followup.json','analysis_v1.json','nas_tests.log')}
for name in ('capture_successor_first_post_clock_closure_20261017.py',
             'capture_successor_first_post_clock_source_20261017.py',
             'capture_successor_first_post_clock_followup_20261017.py',
             'analyze_successor_first_post_clock_stop_20261017.py',
             'test_successor_first_post_clock_stop_20261017.py'):
    mapping[stage/name]=pack/'code'/name
mapping[stage/'successor_first_post_clock_stop_review_20261017.md']=pub.ROOT/'research_lab/reports/successor_first_post_clock_stop_review_20261017.md'
proof={str(dest):pub.immutable_copy(source,dest) for source,dest in mapping.items()}
section='''## 2026-10-17 — First natural post-clock-repair AGT closure: source failure trace

Read research_lab/reports/successor_first_post_clock_stop_review_20261017.md.
First natural final-repair owner AGT long CLOSED by original stop, no PL/manual/
protection incident recorded. Quote607ms at claim; entry exchange clock888ms
after quote, not a localPOSTtrace. BUY1266@.077561 -> SELL1266@.074296,
gross-4.13349 before uncapturedfees/funding; stopfill+.881136vsoriginaltrigger.
Original24receipts reproduce12barcross/3barstop/2Rtarget. UPconfidence.9789;
retainedprefixopen->signal+20.5756%,NOTuniqueimpulsebirth/overextensioncutoff.
Both next Public closes(.075856/.074496) reenter frozen.077265 and source
INVALIDATED; Demo trade-price closes also fall. Entrywindowinvalidation isNOT
an ownedexitcontract; do not install naiveearlyexit rejected by priorall43.
5local/5NAStests,fullparsedanalysisparity,exactsourcepointersretained.
NoAPI/newfeed/runtime/source/settings/Collector/orderchange; goalOPEN.
'''
backup=pub.ROOT/('backups/successor_first_post_clock_docs_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
backup.mkdir()
for name in ('docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md'):
    dest=pub.ROOT/name;before=dest.read_bytes();text=before.decode('utf-8-sig')
    if section.splitlines()[0] in text:raise ValueError('already_documented')
    pub.immutable_copy(dest,backup/name)
    head,tail=text.split('\n',1)
    pending=dest.with_name(dest.name+'.post-clock-stop-doc-stage')
    pending.write_text(head+'\n\n'+section+'\n'+tail.lstrip('\r\n'),encoding='utf-8')
    if dest.read_bytes()!=before:raise ValueError('concurrent_doc_change')
    pending.replace(dest);proof[name]=pub.sha(dest)
pub.guards()
(backup/'publication.json').write_text(json.dumps(proof,sort_keys=True,indent=2))
print(json.dumps(dict(backup=str(backup),files=proof,financial_runtime_unchanged=True),sort_keys=True))
