"""Publish cold accounting evidence, preserving concurrent live documentation."""
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path

stage=Path('/tmp/successor_clock_loss_boundary_20261017')
spec=importlib.util.spec_from_file_location('publication',Path('/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py'))
pub=importlib.util.module_from_spec(spec)
spec.loader.exec_module(pub)
pub.guards()
local=json.loads((stage/'clock_loss_boundary_local_v1.json').read_bytes())
remote=json.loads((stage/'clock_loss_boundary_v1.json').read_bytes())
if local!=remote:
    raise ValueError('local_nas_parity_required')
backup=pub.ROOT/('backups/successor_clock_loss_docs_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
backup.mkdir()
proof={}
for source,dest in [
    (stage/'clock_loss_boundary_v1.json',pub.PACK/'clock_loss_boundary_v1.json'),
    (stage/'successor_clock_loss_boundary_review_20261017.md',pub.ROOT/'research_lab/reports/successor_clock_loss_boundary_review_20261017.md'),
    (stage/'tools/analyze_successor_clock_loss_boundary_20261017.py',pub.PACK/'code/analyze_successor_clock_loss_boundary_20261017.py'),
    (stage/'test_successor_clock_loss_boundary_20261017.py',pub.PACK/'code/test_successor_clock_loss_boundary_20261017.py'),
]:
    proof[str(dest)]=pub.immutable_copy(source,dest)
section='''## 2026-10-17 — Clock loss boundary: economic source cure remains OPEN

Read research_lab/reports/successor_clock_loss_boundary_review_20261017.md.
Frozen357 original owners partitioned by EXISTING claim-age2000ms:316within
(161SL/107PL/48TP,gross-3.78056710,fees26.85936785,net-30.63993495),23over
(13SL/7PL/3TP,net-4.20866936),18unknown(net-.51622437). ActualPOSTclocksunknown;
notcounterfactualPnL/causality/repairforwardeffect. Allcash/IDsconserved.
Withinlong-32.89449084/short+2.25455589: no blanketshortban/sidepromotion.
4localaccountingtests,independentPSgroupcash,NAS/localfullparsedparity.
NoAPI/archive-rescan/runtime/source/config/Collector/orderchange.
FirstnaturalAGTfillafterclockrepairhasrecordedNEWreduceOnlySLandTP;see
successor_quote_lifetime_first_natural_fill_20261017.md. Recordedverification,
notnew signedquery/economicproof. Do not repeat exhaustedsource/thresholdgrids.
'''
for name in ('docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md'):
    dest=pub.ROOT/name
    before=dest.read_bytes()
    text=before.decode('utf-8-sig')
    if section.splitlines()[0] in text:
        raise ValueError('already_documented')
    pub.immutable_copy(dest,backup/name)
    head,tail=text.split('\n',1)
    pending=dest.with_name(dest.name+'.clock-loss-doc-stage')
    pending.write_text(head+'\n\n'+section+'\n'+tail.lstrip('\r\n'),encoding='utf-8')
    if dest.read_bytes()!=before:
        raise ValueError('concurrent_doc_edit:'+name)
    pending.replace(dest)
    proof[name]=pub.sha(dest)
pub.guards()
(backup/'publication.json').write_text(json.dumps(proof,sort_keys=True,indent=2))
print(json.dumps(dict(backup=str(backup),files=proof,financial_runtime_unchanged=True),sort_keys=True))
