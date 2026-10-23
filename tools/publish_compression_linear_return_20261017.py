"""Publish a research arithmetic correction; never install a live strategy."""
from datetime import datetime,timezone
import importlib.util
import json
from pathlib import Path

stage=Path('/tmp/compression_linear_return_20261017')
spec=importlib.util.spec_from_file_location('publication',Path('/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py'))
pub=importlib.util.module_from_spec(spec);spec.loader.exec_module(pub)
pub.guards()
if json.loads((stage/'reconciliation_local_v1.json').read_bytes())!=json.loads((stage/'reconciliation_v1.json').read_bytes()):
    raise ValueError('complete_local_nas_reconciliation_parity')
legacy=stage/'research_lab/reports/compression_reclaim_v1_exploratory_20260802.json'
if pub.sha(legacy)!='cf6dfc9aa90ecd1295ea33b2f877a9f6d7d4e0a775fbfb4f094550515b69fffd':
    raise ValueError('immutable_legacy_report_pin')
pack=pub.ROOT/'data_lake/research/compression_linear_return_correction_20261017_v1'
mapping={legacy:pack/'original_report.json',stage/'reconciliation_v1.json':pack/'reconciliation_v1.json',
    stage/'nas_tests.log':pack/'nas_tests.log',
    stage/'research_lab/scripts/evaluate_compression_reclaim_v1.py':pack/'code/evaluate_compression_reclaim_v1.py',
    stage/'research_lab/tests/test_compression_reclaim_linear_return.py':pack/'code/test_compression_reclaim_linear_return.py',
    stage/'tools/reconcile_compression_linear_return_20261017.py':pack/'code/reconcile_compression_linear_return_20261017.py',
    stage/'tools/test_compression_linear_reconciliation_20261017.py':pack/'code/test_compression_linear_reconciliation_20261017.py',
    stage/'compression_linear_return_correction_review_20261017.md':pub.ROOT/'research_lab/reports/compression_linear_return_correction_review_20261017.md'}
proof={str(dest):pub.immutable_copy(source,dest) for source,dest in mapping.items()}
section='''## 2026-10-17 — Research Short-return arithmetic corrected; no strategy promotion

Read research_lab/reports/compression_linear_return_correction_review_20261017.md.
Old LOCAL compression/reclaim script used entry/exit-1 for Short, not the linear
(entry-exit)/entry fixed-quantity USDT-M return. Corrected helper/schema and
retained modeled exit prices; immutable existing-output refusal. Old reportcf6d
unchanged. All1348events/4044outcomes recalculated from stored evidence; raw
horizonexitnotretained/algebraexplicit. All9gross/netgroupsremainnegative.
9local/9NASmanager-imagetests/fullparsedreconciliationparity. Scriptwasabsent
fromproductionroot; correctionstoredCOLDpackonly,NOTliveenginefix/restart.
NoAPI/marketreplay/source/settings/activation/Collector/orderchange; goalOPEN.
Successor24hcandlelabelisNOTautomaticpositionexit; longestfrozen357hold12.2475h.
'''
backup=pub.ROOT/('backups/compression_linear_return_docs_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
backup.mkdir()
for name in ('docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md'):
    dest=pub.ROOT/name;before=dest.read_bytes();text=before.decode('utf-8-sig')
    if section.splitlines()[0] in text:raise ValueError('already_documented')
    pub.immutable_copy(dest,backup/name)
    first,rest=text.split('\n',1)
    pending=dest.with_name(dest.name+'.compression-linear-doc-stage')
    pending.write_text(first+'\n\n'+section+'\n'+rest.lstrip('\r\n'),encoding='utf-8')
    if dest.read_bytes()!=before:raise ValueError('concurrent_doc_edit')
    pending.replace(dest);proof[name]=pub.sha(dest)
pub.guards()
(backup/'publication.json').write_text(json.dumps(proof,sort_keys=True,indent=2))
print(json.dumps(dict(backup=str(backup),files=proof,financial_runtime_unchanged=True),sort_keys=True))
