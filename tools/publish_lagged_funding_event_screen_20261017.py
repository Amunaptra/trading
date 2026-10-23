"""Cold-source evidence publication only; no production research module install."""
from datetime import datetime,timezone
import importlib.util
import json
from pathlib import Path

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/lagged_funding_event_20261017')


def main():
    spec=importlib.util.spec_from_file_location('guard','/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py')
    guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard);guard.guards()
    proof=json.loads((STAGE/'verification_v1.json').read_text())
    if proof['tests_passed']!=23 or not proof['independent_all_components_and_scenarios_equal']:raise ValueError('independent_proof_required')
    for name,pin in proof['input_sha256'].items():
        if guard.sha(STAGE/name)!=pin:raise ValueError('sealed_results_changed')
    policy=ROOT/'execution_layer_v4/config/successor_evaluation_v2.json'
    if guard.sha(policy)!='59fcad046b9c532b18f7c7243acf45e96b0f8b87ae2bcc090e1389f5c987778d':raise ValueError('evaluation_policy_drift')
    packet=ROOT/'data_lake/research/lagged_funding_event_20261017_v1'
    mapping={STAGE/name:packet/name for name in ('readiness_v1.json','rate_persistence_v1.json','price_screen_v1.json','verification_v1.json')}
    for directory in ('tools','research_lab'):
        for source in (STAGE/directory).rglob('*.py'):
            mapping[source]=packet/'code'/source.relative_to(STAGE)
    for name in ('LaggedFundingEventResearchContractV1.md','LaggedFundingRatePersistenceDiagnosticV1.md','LaggedFundingPriceScreenV1.md'):
        mapping[STAGE/'docs/arch/strategy_acquisition_v1'/name]=ROOT/'docs/arch/strategy_acquisition_v1'/name
    report='research_lab/reports/lagged_funding_event_price_screen_review_20261017.md'
    mapping[STAGE/'report.md']=ROOT/report
    files={str(dest.relative_to(ROOT)):guard.immutable_copy(source,dest) for source,dest in mapping.items()}
    backup=ROOT/('backups/lagged_funding_screen_docs_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    backup.mkdir(parents=True,exist_ok=False)
    section='''## 2026-10-17 — Distinct lagged funding event source: negative conditional prebuild

Read research_lab/reports/lagged_funding_event_price_screen_review_20261017.md.
Not old funding z-score/next1h test: two past payments forecast next nominal
clock, last-rate receiver side, fixed-5m/+5m event window, single-leg/nohedge.
Frozen March-AprilTRAIN only; no retired validation/holdout/Audit opened.
438funding files/43912rows ->1443proposals/1406capacityselected,37excluded.
1404onepayment targets+2UNKNOWN retained; positive receiver rates1309 do NOT
establish net edge.114existing5mfiles/4216keys ->1404conditional measurements.
Mean price-0.234219%,fundingOPENproxy+0.240866%,basefriction-0.099941%,
net-0.093293% per observed entry notional.10/20bp-side means-0.193234/-0.393116%.
OLD-CACHE/nonofficial-provenance exploratory screen, NOT actual cash/fills or
SL/TP/liquidation/whole1406/accountreturn proof. No tuning/promotion/build of
this exact variant.23local/23NAS tests+independentDecimal50 raw1404allcomponents/
3scenario verification. First verifier selfjoin hit192MB; narrowed required-key
join passed same memory budget, original source retained. Zero exchange/API/
Collector/order/runtime/config/service changes. Production research module NOT
installed; cold evidence/code/threeprotocols/report only. Main root-remedy goal
OPEN; preserve existing source and successful/failed evidence, no new gates.'''
    for name in ('docs/ops/CURRENT_PROJECT_HANDOFF.md','CHANGELOG_AFTER_FULL_BACKUP.md'):
        dest=ROOT/name;before=dest.read_bytes();text=before.decode('utf-8-sig')
        if section.splitlines()[0] in text:raise ValueError('section_already_published')
        guard.immutable_copy(dest,backup/name)
        head,tail=text.split('\n',1);pending=dest.with_name(dest.name+'.lagged-funding-doc-stage')
        pending.write_text(head+'\n\n'+section+'\n\n'+tail.lstrip('\r\n'),encoding='utf-8')
        if dest.read_bytes()!=before:raise ValueError('concurrent_doc_edit')
        pending.replace(dest);files[name]=guard.sha(dest)
    guard.guards()
    if guard.sha(policy)!='59fcad046b9c532b18f7c7243acf45e96b0f8b87ae2bcc090e1389f5c987778d':raise ValueError('evaluation_policy_changed')
    with (backup/'publication.json').open('x') as stream:json.dump(dict(files=files,financial_runtime_unchanged=True,source_promoted=False),stream,indent=2)
    print(json.dumps(dict(published_files=len(files),backup=str(backup),report=report,financial_runtime_unchanged=True)))


if __name__=='__main__':main()
