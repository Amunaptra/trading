"""Injected cold GET failure followed by real signed Demo ownership proof.

No order/config/ledger writes; this is NOT a real network outage test.
"""
from contextlib import closing
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3
import sys
import hashlib


def main():
    root=Path('/srv/ai-server/trading')
    archived=Path(__file__).resolve().parent
    if archived.parent.parent!=(root/'backups').resolve() or not archived.parent.name.startswith('partial_probe_cleanup_stage_'):
        raise ValueError('exact_archived_recovery_tools_required')
    proof=json.loads((archived.parent/'proof.json').read_text())
    name='test_successor_parallel_demo.py'
    if (proof.get('passed') is not True or proof.get('result')!={'tests':56,'skips':0,'passed':True,'financial_test_invoked':False,'actual_partial_exit_proven':False}
            or hashlib.sha256((archived/name).read_bytes()).hexdigest()!=proof['tool_hashes'][name]):
        raise ValueError('tested_recovery_helper_required')
    import tools
    tools.__path__=[str(archived),*tools.__path__]
    from tools.test_successor_parallel_demo import final_account_after_cleanup
    from tools.verify_successor_full_universe import account_evidence,DemoAccountReadUnavailable
    from tools.successor_protected_refresh_boundary import verified_boundary
    from execution_layer_v4.src.successor_reservations_v2 import ACTIVE
    calls=[]
    def read(path):
        calls.append('INJECTED_FAILURE' if not calls else 'REAL_SIGNED_DEMO_GET')
        if len(calls)==1:raise DemoAccountReadUnavailable(dict(error={'code':'ReadTimeout'}))
        return account_evidence(path)
    account,events=final_account_after_cleanup(root,read)
    with closing(sqlite3.connect('file:'+str(root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')+'?mode=ro',uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        rows=[dict(json.loads(raw),state=state) for state,raw in db.execute('SELECT state,payload FROM reservations WHERE state IN (?,?,?,?)',ACTIVE)]
    boundary=verified_boundary(rows,account)
    result=dict(fault_injected=True,actual_network_outage_proven=False,calls=calls,
        read_recovery=events,protected_boundary=boundary,passed=len(calls)==2 and len(events)==1,
        exchange_writes=0,config_writes=0,ledger_writes=0,financial_source_changed=False,overall_goal_complete=False)
    output=root/'research_lab/reports'/('successor_final_read_recovery_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    with output.open('x') as stream:json.dump(result,stream,indent=2)
    print(json.dumps(dict(report=str(output),passed=result['passed'],fault_injected=True,
        actual_network_outage_proven=False,natural_protected=len(boundary),exchange_writes=0)),flush=True)


if __name__=='__main__':main()
