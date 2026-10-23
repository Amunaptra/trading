"""Publish the inert candidate and unresolved boundary; no financial deploy."""
from datetime import datetime,timezone
import importlib.util
import json
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/lagged_session_source_20261017')


def main():
    spec=importlib.util.spec_from_file_location('guard','/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py')
    guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard);guard.guards()
    proof=json.loads((STAGE/'prototype_proof_v1.json').read_text())
    if proof['tests_passed']!=10 or not proof['original_live_source_pin_matches'] or proof['returns_evaluated']:
        raise ValueError('verified_inert_prototype_required')
    packet=ROOT/'data_lake/research/lagged_session_source_20261017_v1'
    files={}
    for path in STAGE.rglob('*'):
        if path.is_file() and path.suffix in ('.py','.md','.json','.gz'):
            dest=packet/path.relative_to(STAGE)
            files[str(dest.relative_to(ROOT))]=guard.immutable_copy(path,dest)
    contract='docs/arch/strategy_acquisition_v1/LaggedSessionSourcePrebuildV1.md'
    files[contract]=guard.immutable_copy(STAGE/contract,ROOT/contract)
    backup=ROOT/('backups/lagged_session_prototype_docs_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir(parents=True,exist_ok=False)
    section='''## 2026-10-17 — Distinct same-session source: inert prototype, economics NOT measured

Read docs/arch/strategy_acquisition_v1/LaggedSessionSourcePrebuildV1.md.
User scope stays single-leg perpetual. Source author repository HEAD pinned
5693993e108f2b3668bd21b1dd36ae31f79d8fcd; full main code inspected, figure
dictionary fetched at exactcommit. Publisher429 not retried; Reading botblocked.
BTC08day/20night reversal/reversal;ETH05day reversal/17night long. NIGHT/DAY
label order originally transposed locally; source-order regression failed and
corrected BEFORE anyprice measurement. Closed1h actualend clocks used; adapter
is NOT claimed exactKraken/paper replay. Source in-sample policysearch is NOT
positive Binance economic proof.10local/10NAS purecausal/authority tests PASS.
No prices/returns/funding performance evaluated; no SL/TP/liquidation policy.
Onlycoldpack source/tests/proof and contract/docs published; source adapter is
NOT installed in live alpha/V4 imports. Originalnative/settings/activation pins
unchanged; zeroexchange/runtime/Collector/service/order changes. Next explicit
measurement protocol must precede any outcomes; no25policy/hourgrid or retired
holdout. This is an unqualified candidate, NOT current-stop root repair.
Goal OPEN. Do not report these10tests as financial success.'''
    for name in ('docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md'):
        dest=ROOT/name;before=dest.read_bytes();text=before.decode('utf-8-sig')
        if section.splitlines()[0] in text:raise ValueError('section_exists')
        guard.immutable_copy(dest,backup/name)
        first,tail=text.split('\n',1);pending=dest.with_name(dest.name+'.session-source-doc-stage')
        pending.write_text(first+'\n\n'+section+'\n\n'+tail.lstrip('\r\n'),encoding='utf-8')
        if dest.read_bytes()!=before:raise ValueError('concurrent_doc_change')
        pending.replace(dest);files[name]=guard.sha(dest)
    guard.guards()
    with (backup/'publication.json').open('x') as stream:json.dump(dict(files=files,financial_runtime_unchanged=True,economic_source_qualified=False),stream,indent=2)
    print(json.dumps(dict(published_files=len(files),backup=str(backup),financial_runtime_unchanged=True)))


if __name__=='__main__':main()
