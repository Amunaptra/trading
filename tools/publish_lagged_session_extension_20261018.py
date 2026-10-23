"""Cold negative experiment evidence; no financial source/runtime deployment."""
from datetime import datetime,timezone
import importlib.util
import json
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/lagged_session_extension_20261018')
PACKET=ROOT/'data_lake/research/lagged_session_extension_20261018_v1'
SECTION='''## 2026-10-18 — Same-session temporal extension NEGATIVE; no promotion

Read research_lab/reports/lagged_session_temporal_extension_review_20261018.md.
Frozen May1-19 oldTRAIN slice,76slots/74observed/2outside; no locked Audit read.
BTC37/ETH37, BOTH price-only negative.5bp/PERSIDE mean net BTC-0.234604%
to-0.233182%,ETH-0.309322%; all10/20bp results negative. Earlier March-April
positive sign did NOT persist. Do not fitstop/flip hours/selectETH to rescue.
All74 TRADEhourly paths independently recomputed, not Mark/first-hit/stop replay.
MaxMAE BTCday2.800749%/night2.340724%;ETHday3.161455%/night4.424438%.
8existing official ZIPs rehashed;6priorchecksumlinks+2newCDNchecksumGETs only,
zeroZIPdownload/tradingAPI/Collectorcalls.24local/24NAS tests andDecimal50 all74
directions/cash verified. Financial code/settings/activation/evaluation pins
unchanged. Coldpacket lagged_session_extension_20261018_v1 only; source NOT
installed or connected. No financial/runtime/service/order change. This removes
an unqualified replacement candidate, NOT a fix of currentstops. GoalOPEN.
Backup: {backup}.'''


def main():
    spec=importlib.util.spec_from_file_location('guard','/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py')
    guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard);guard.guards()
    proof=json.loads((STAGE/'verification_v1.json').read_text())
    if proof['tests_passed']!=24 or proof['economic_source_qualified'] or proof['independent_raw_path_recomputations']!=74:
        raise ValueError('verified_full_negative_screen_required')
    for filename,key in [('manifest_v1.json','manifest_sha256'),('extension_v1.json','extension_sha256')]:
        if guard.sha(STAGE/filename)!=proof[key]:raise ValueError('sealed_artifact_changed')
    policy=ROOT/'execution_layer_v4/config/successor_evaluation_v2.json'
    before_policy=guard.sha(policy)
    if before_policy!='59fcad046b9c532b18f7c7243acf45e96b0f8b87ae2bcc090e1389f5c987778d':raise ValueError('policy_drift')
    files={}
    for filename in ('manifest_v1.json','extension_v1.json','verification_v1.json','protocol.md'):
        files[str((PACKET/filename).relative_to(ROOT))]=guard.immutable_copy(STAGE/filename,PACKET/filename)
    for path in STAGE.rglob('*.py'):
        dest=PACKET/'code'/path.relative_to(STAGE)
        files[str(dest.relative_to(ROOT))]=guard.immutable_copy(path,dest)
    for filename in ('docs/arch/strategy_acquisition_v1/LaggedSessionTemporalExtensionV1.md','research_lab/reports/lagged_session_temporal_extension_review_20261018.md'):
        files[filename]=guard.immutable_copy(STAGE/filename,ROOT/filename)
    backup=ROOT/('backups/lagged_session_extension_docs_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir(parents=True,exist_ok=False)
    section=SECTION.format(backup=backup.name)
    for filename in ('docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md'):
        dest=ROOT/filename;before=dest.read_bytes();text=before.decode('utf-8-sig')
        if SECTION.splitlines()[0] in text:raise ValueError('section_exists')
        guard.immutable_copy(dest,backup/filename)
        first,tail=text.split('\n',1);pending=dest.with_name(dest.name+'.session-extension-doc-stage')
        pending.write_text(first+'\n\n'+section+'\n\n'+tail.lstrip('\r\n'),encoding='utf-8')
        if dest.read_bytes()!=before:raise ValueError('concurrent_doc_change')
        pending.replace(dest);files[filename]=guard.sha(dest)
    guard.guards()
    if guard.sha(policy)!=before_policy:raise ValueError('evaluation_policy_changed')
    receipt=dict(files=files,backup=str(backup),economic_source_qualified=False,financial_runtime_unchanged=True)
    with (backup/'publication.json').open('x') as stream:json.dump(receipt,stream,indent=2)
    print(json.dumps(dict(backup=str(backup),files=len(files),financial_runtime_unchanged=True,economic_source_qualified=False)))


if __name__=='__main__':main()
