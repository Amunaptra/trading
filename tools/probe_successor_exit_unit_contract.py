"""Current native PL unit behavior; synthetic prices, no exchange/network writes."""
from datetime import datetime,timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

ROOT=Path('/srv/ai-server/trading')


def probe(candidate,settings):
    rows=[]
    for side in ('long','short'):
        sign=Decimal(1) if side=='long' else Decimal(-1)
        for cashrisk in (Decimal('.5'),Decimal('1'),Decimal('2'),Decimal('4')):
            entry=Decimal('100');qty=Decimal('1');stop=entry-sign*cashrisk
            price=entry+sign*cashrisk*Decimal('.5')
            plan=dict(engine='cpc_successor_entry_v2',timeframe='5m',initial_stop=str(stop))
            result=candidate(settings,plan,side,entry,price,stop,qty,Decimal('.00001'))
            rows.append(dict(side=side,initial_cashrisk=str(cashrisk),notional='100',
                synthetic_unrealized_r='.5',active=result['active'],reason=result['reason'],
                locked_r=str((Decimal(result['candidate_stop'])-entry)*sign/cashrisk) if result.get('candidate_stop') else None,
                native_output=result))
    return rows


def main():
    from execution_layer_v4.profit_lock_mirror_once import usdt_profit_lock_candidate
    settings_path=ROOT/'execution_layer_v4/config/settings.json'
    raw=settings_path.read_bytes()
    # Pass only the relevant non-secret policy, never auth/credentials.
    settings=dict(profit_lock_mirror=json.loads(raw).get('profit_lock_mirror') or {})
    with patch('requests.sessions.Session.request',side_effect=AssertionError('network_forbidden')):
        rows=probe(usdt_profit_lock_candidate,settings)
    proof=dict(rows=rows,settings_sha256=hashlib.sha256(raw).hexdigest(),
        native_source_sha256=hashlib.sha256((ROOT/'execution_layer_v4/profit_lock_mirror_once.py').read_bytes()).hexdigest(),
        role='CURRENT_NATIVE_POLICY_SYNTHETIC_UNIT_BEHAVIOR_NOT_HISTORICAL_ANCESTRY_OR_RETURN_SIMULATION',
        exchange_requests=0,financial_writes=0,runtime_authority='NONE')
    artifact=ROOT/'research_lab/reports'/('successor_exit_unit_contract_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    if artifact.exists():raise ValueError('new_artifact_required')
    artifact.write_text(json.dumps(proof,indent=2),encoding='utf-8')
    print(json.dumps(dict(report=str(artifact),settings_sha256=proof['settings_sha256'],
        rows=[{k:r[k] for k in ('side','initial_cashrisk','synthetic_unrealized_r','active','locked_r')} for r in rows],
        exchange_requests=0,financial_writes=0)))

if __name__=='__main__':main()
