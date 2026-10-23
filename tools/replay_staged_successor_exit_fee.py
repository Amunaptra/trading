"""Compare old/fixed pure candidates under CURRENT settings; never submit orders."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
from tools.test_successor_exit_fee_contract import candidate_from_source
from tools.probe_successor_exit_unit_contract import probe

ROOT=Path('/srv/ai-server/trading')
STAGE=Path('/tmp/successor_exit_fee_contract/tmp/successor_exit_fee_contract/profit_lock_mirror_once.py')

if __name__=='__main__':
    live=ROOT/'execution_layer_v4/profit_lock_mirror_once.py'
    raw=(ROOT/'execution_layer_v4/config/settings.json').read_bytes()
    settings=dict(profit_lock_mirror=json.loads(raw).get('profit_lock_mirror') or {})
    before=probe(candidate_from_source(live),settings)
    after=probe(candidate_from_source(STAGE),settings)
    proof=dict(before=before,after=after,live_source_sha256=hashlib.sha256(live.read_bytes()).hexdigest(),
        staged_source_sha256=hashlib.sha256(STAGE.read_bytes()).hexdigest(),settings_sha256=hashlib.sha256(raw).hexdigest(),
        exchange_requests=0,financial_writes=0,economic_counterfactual=False,
        role='CURRENT_POLICY_PURE_SYNTHETIC_CANDIDATES_NOT_RETURN_OR_HISTORICAL_POLICY_PROOF')
    artifact=ROOT/'research_lab/reports'/('successor_exit_fee_replay_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    if artifact.exists():raise ValueError('new_artifact_required')
    artifact.write_text(json.dumps(proof,indent=2),encoding='utf-8')
    print(json.dumps(dict(report=str(artifact),comparisons=[dict(side=b['side'],risk=b['initial_cashrisk'],
        old_fee=b['native_output']['fee_buffer_usdt'],new_fee=a['native_output']['fee_buffer_usdt'],
        old_lock_r=b['locked_r'],new_lock_r=a['locked_r']) for b,a in zip(before,after)],
        exchange_requests=0,financial_writes=0)))
