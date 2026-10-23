"""Reproduce current retest semantics with actual causal closed-bar inputs."""
import json,hashlib,sys
from pathlib import Path
from datetime import datetime,timezone
from research_lab.cpc_successor_v1.entry_window_v2 import build_entry_window
root=Path('/srv/ai-server/trading')
source=Path(sys.argv[1]) if len(sys.argv)>1 else root/'research_lab/reports/successor_natural_loss_evidence_20261009T185955Z.json'
if source.resolve().parent!=(root/'research_lab/reports').resolve():raise ValueError('report_source_required')
rows=json.loads(source.read_text())['rows']
inventory=json.loads((root/'research_lab/reports/successor_natural_loss_inventory_20261009T185338Z.json').read_text())
signals={r['successor_candidate_id']:r['signal_plan'] for r in inventory['rows']}
policy=json.loads((root/'research_lab/config/cpc_successor_entry_window_v2.json').read_text())
results=[]
for row in rows:
    p=row['pattern']
    if p.get('route')!='CLOSED_5M_RETEST_RECLAIM':continue
    structure=dict(schema_version='CPCSuccessorCausalStructureV1',status='EVIDENCE_READY',
        runtime_authority='NONE',execution_authority='NONE',closed_bar_only=True,
        symbol=row['symbol'],side=row['side'],decision_time=p['decision_time'],source_1h_close=p['decision_time'],
        liquidity_context={'quote_volume_24h':100000000},regime=p.get('regime_context'))
    bars=row['causal_pre_bars']
    # Barriers/volume fixture only: this replay tests route geometry, not
    # readmission, economic quality, or historical market authority.
    result=build_entry_window(structure=structure,closed_5m_bars=bars,barriers=[],policy=policy,as_of_ms=p['as_of_ms'])
    reproduced=(result.get('route')==p['route'] and result.get('signal_close_time')==p['signal_close_time']
        and result.get('frozen_breakout_level')==p['frozen_breakout_level'])
    between=[b for b in bars if p['first_breakout_close_time']<=b['close_time']<p['signal_close_time']]
    sign=1 if row['side']=='long' else -1
    correction=any(sign*(float(right['close'])-float(left['close']))<0 for left,right in zip(between,between[1:]))
    results.append(dict(symbol=row['symbol'],candidate=row['candidate'],reproduced=reproduced,
        outcome=row['outcome'],source_evidence_id_match=p.get('source_evidence_id')==signals[row['candidate']].get('source_evidence_id'),
        original_route=p['route'],replayed_route=result.get('route'),reason=result.get('reason_codes'),
        prior_correction_close_observed=correction,base_complete=sum(b['close_time']<=p['decision_time'] for b in bars)>=12))
artifact=root/'research_lab/reports'/('successor_retest_contract_replay_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
proof=dict(rows=results,source=str(source),code_sha256=hashlib.sha256((root/'research_lab/cpc_successor_v1/entry_window_v2.py').read_bytes()).hexdigest(),
    scope='ROUTE_SEMANTICS_ONLY_NOT_ECONOMIC_READMISSION',exchange_requests=0,financial_writes=0)
artifact.write_text(json.dumps(proof,indent=2));print(json.dumps(dict(report=str(artifact),**proof)))
