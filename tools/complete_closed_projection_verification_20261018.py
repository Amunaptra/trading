"""Join installed tests, natural branch log and actual Q closure without API."""
from datetime import datetime
import hashlib
import json
from pathlib import Path

PACK=Path('data_lake/research/successor_closed_projection_20261018_v1/deployment')


def main():
    deploy=json.loads((PACK/'deployment_v1.json').read_bytes())
    tests=json.loads((PACK/'installed_tests_v1.json').read_bytes())
    runtime=json.loads((PACK/'runtime_verification_v1.json').read_bytes())
    logs=json.loads((PACK/'natural_closure_log_proof_v1.json').read_bytes())
    capture=json.loads((PACK/'post_deploy_capture_v1.json').read_bytes())
    cid='e85575415538656c0e2a42c3d4ab219846449bc1dc9cba4aeb5ddfaf1a7568b5'
    row=next(r for r in capture['owners'] if r['candidate']==cid)
    if row['state']!='CLOSED' or row['owner']['exit_progress']['closure_ready'] is not True:
        raise ValueError('conserved_closed_owner_required')
    matched=[]
    for report in logs['reports']:
        guard=report['guard']or{}
        for owner in (guard.get('closed_owner_projection')or{}).get('resolved',[]):
            if owner['candidate_id']==cid:
                if (owner['entry_order_id']!=row['owner']['entry_order']['orderId'] or guard['active']
                    or report['state_write_skipped'] or report['open_position_count'] or report['open_order_count']):
                    raise ValueError('exact_natural_projection_required')
                matched.append(report)
    if len(matched)!=1:raise ValueError('one_exact_natural_resolution_required')
    if tests['installed_sha256']!=deploy['installed_sha256'] or tests['tests_run']!=29 or tests['failures'] or tests['errors'] or tests['skipped']:
        raise ValueError('actual_installed_tests_required')
    if not runtime['normal_manager_cycle_verified'] or not runtime['source_financial_pins_unchanged']:
        raise ValueError('normal_runtime_and_policy_evidence_required')
    closed=datetime.fromisoformat(row['canonical']['closed_at'])
    resolved=datetime.fromisoformat(matched[0]['updated_at'])
    if resolved<=closed:raise ValueError('natural_resolution_clock')
    proof=dict(installed_sha256=deploy['installed_sha256'],backup=deploy['backup'],installed_tests=29,
        natural_closed_owner_resolution_verified=True,candidate=cid,closed_at=closed.isoformat(),
        projection_resolved_at=resolved.isoformat(),close_to_observed_resolution_seconds=(resolved-closed).total_seconds(),
        pending_order_prior_guard_preserved=any((r['guard']or{}).get('active') and r['open_order_count']==1 for r in logs['reports']),
        proof_inputs_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in PACK.glob('*v1.json')},
        exchange_requests=0,order_writes=0,restarts=0,source_financial_pins_unchanged=True,
        economic_cure_established=False,overall_trading_goal_complete=False)
    with (PACK/'live_completion_v1.json').open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
    print(json.dumps(proof,sort_keys=True))


if __name__=='__main__':main()
