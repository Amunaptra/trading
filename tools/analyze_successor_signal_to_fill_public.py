"""Describe recorded Public Last paths, never infer a missing continuous price."""
from collections import Counter
import hashlib
import json
from pathlib import Path
from tools.collect_successor_signal_to_fill_public import classify, PIN

BASE=Path(__file__).resolve().parents[1]


def analyze(base=BASE):
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    source=base/'research_lab/reports/successor_fresh14_source_review_20261017_v1.json'
    if sha(source)!=PIN:raise ValueError('frozen_cohort_identity')
    original=json.loads(source.read_bytes())['rows']
    by_id={r['candidate']:r for r in original}
    if len(by_id)!=14:raise ValueError('whole14_identity')
    folder=base/'data_lake/research/successor_signal_to_fill_20261017_local'
    paths=sorted((folder/'connector_v1').glob('*.json'))
    if len(paths)!=14:raise ValueError('whole14_responses_required')
    rows=[];seen=set();pins={}
    for path in paths:
        if path.stat().st_size>3*1024**2:raise ValueError('packet_bound')
        packet=json.loads(path.read_bytes());q=packet['query'];cid=q['candidate']
        if cid in seen or cid not in by_id:raise ValueError('packet_candidate_identity')
        seen.add(cid);r=by_id[cid]
        expected=dict(candidate=cid,symbol=r['symbol'],side=r['side'],outcome=r['outcome'],
                      start_ms=r['signal_close_ms']+1,end_ms=r['entry_fill_ms'],level=r['frozen_level'])
        if q!=expected or packet['transport']!='BINANCE_MARKET_DATA_CONNECTOR':raise ValueError('query_identity')
        envelope=packet['envelope']
        if envelope.get('isError'):raise ValueError('connector_error')
        trades=envelope['structuredContent']['result']
        facts=classify(trades,start=q['start_ms'],end=q['end_ms'],side=q['side'],level=q['level'])
        rows.append(dict(**q,**facts,prepared_ms=r['prepared_ms'],submitted_ms=r['submitted_ms']))
        pins[path.name]=sha(path)
    groups={}
    for outcome in ('stop','profit_lock','tp1'):
        chosen=[r for r in rows if r['outcome']==outcome]
        groups[outcome]=dict(count=len(chosen),trades=sum(r['trade_count'] for r in chosen),
            assessments=dict(Counter(r['assessment'] for r in chosen)),
            maximum_tail_gap_ms=max((r.get('tail_gap_to_recorded_fill_ms',0) for r in chosen),default=None))
    failure=folder/'observations_v1.json'
    cli=json.loads(failure.read_bytes())
    if cli['state']!='STOPPED_UNAVAILABLE' or cli['cli_invocations']!=1:raise ValueError('retained_cli_failure_identity')
    return dict(rows=rows,groups=groups,all14_candidates_verified=True,
        total_returned_trades=sum(r['trade_count'] for r in rows),
        qualities=dict(Counter(r['quality'] for r in rows)),source_sha256=PIN,
        connector_packet_sha256=pins,failed_cli_sha256=sha(failure),
        current_protocol_sha256=sha(base/'docs/arch/cpc_successor_v1/SignalToFillPublicPathDiagnosticV1.md'),
        original_cli_protocol_sha256=cli['protocol_sha256'],
        connector_invocations=14,failed_cli_invocations=1,exact_http_attempt_count_unknown=True,
        subsecond_quote_path_observed=False,historical_public_demo_clock_sync_proved=False,
        causality_of_losses_proved=False,new_gate_created=False,runtime_changes=0,financial_writes=0)


if __name__=='__main__':
    result=analyze()
    result['implementation_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    target=BASE/'research_lab/reports/successor_signal_to_fill_public_20261017_v1.json'
    with target.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2,sort_keys=True)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','connector_packet_sha256')}))
