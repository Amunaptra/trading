"""Publish cold sealed economic evidence and backed-up documentation only."""
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/lagged_session_source_20261017')
PACKET = ROOT/'data_lake/research/lagged_session_source_20261017_v1'
SECTION = '''## 2026-10-17 — Same-session preliminary economics: cost-sensitive, NOT qualified

Read research_lab/reports/lagged_session_price_screen_review_20261017.md.
Single-leg perpetual scope unchanged. Frozen March-April oldTRAIN244slots:
242observed/2outside; BTC121/ETH121. Mean net at5bp/PERSIDE BTC+0.067280%
to+0.068944%,ETH+0.258020%;10bp BTCnegative/ETH+0.157960%;20bp bothnegative.
Not actual fills/accountROI/SLTP/liquidation or independent strategy selection.
14official archives checksumverified; only14CDNchecksum requests,zeroZIPdownloads,
zero tradingAPI/Collector calls. Official replay and cached directions/allcash
components equal. IndependentDecimal50 joins and18local/18NAS testsPASS.
V2official metadata corrects inheritedcachelabel without changing244rows/results;
V1retained. Funding settlementMark/ownership and execution remain proxy/bounded.
Bothassets retained; do not selectETH-only or tune oldcohort. Source ONLYcoldpack,
no runtime/import/config/risk/service/order change; financialpins unchanged.
Packet lagged_session_source_20261017_v1; next independently predeclared evaluation
and strategy-owned protective semantics required before promotion. Economic root
remedy remains OPEN. Backup: {backup}.'''


def main():
    spec = importlib.util.spec_from_file_location('guard', '/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py')
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    guard.guards()
    proof = json.loads((STAGE/'final_evidence_proof_v1.json').read_text())
    if proof['tests_passed'] != 18 or not proof['financial_pins_unchanged'] or proof['economic_source_qualified']:
        raise ValueError('final18_proof_required')
    for name, digest in proof['artifacts_sha256'].items():
        if guard.sha(STAGE/name) != digest:
            raise ValueError('sealed_artifact_mismatch')
    files = {}
    names = (*proof['artifacts_sha256'], 'final_evidence_proof_v1.json')
    for name in names:
        dest = PACKET/name
        files[str(dest.relative_to(ROOT))] = guard.immutable_copy(STAGE/name, dest)
    for path in (STAGE/'tools').glob('*lagged_session*20261017.py'):
        dest = PACKET/'economic_screen_20261017/code'/path.name
        files[str(dest.relative_to(ROOT))] = guard.immutable_copy(path, dest)
    docs = ('docs/arch/strategy_acquisition_v1/LaggedSessionPriceScreenV1.md',
            'docs/arch/strategy_acquisition_v1/LaggedSessionOfficialReconciliationV1.md',
            'research_lab/reports/lagged_session_price_screen_review_20261017.md')
    for name in docs:
        files[name] = guard.immutable_copy(STAGE/name, ROOT/name)
    backup = ROOT/('backups/lagged_session_economics_docs_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir(parents=True, exist_ok=False)
    section = SECTION.format(backup=backup.name)
    for name in ('docs/ops/CURRENT_PROJECT_HANDOFF.md', 'CHANGELOG_AFTER_FULL_BACKUP.md'):
        dest = ROOT/name
        before = dest.read_bytes()
        text = before.decode('utf-8-sig')
        if SECTION.splitlines()[0] in text:
            raise ValueError('section_exists')
        guard.immutable_copy(dest, backup/name)
        first, tail = text.split('\n', 1)
        pending = dest.with_name(dest.name+'.lagged-session-economic-stage')
        pending.write_text(first+'\n\n'+section+'\n\n'+tail.lstrip('\r\n'), encoding='utf-8')
        if dest.read_bytes() != before:
            raise ValueError('concurrent_doc_change')
        pending.replace(dest)
        files[name] = guard.sha(dest)
    guard.guards()
    receipt = dict(files=files, backup=str(backup), financial_runtime_unchanged=True,
                   economic_source_qualified=False, tests_passed=18)
    with (backup/'publication.json').open('x') as stream:
        json.dump(receipt, stream, indent=2)
    print(json.dumps(receipt))


if __name__ == '__main__':
    main()
