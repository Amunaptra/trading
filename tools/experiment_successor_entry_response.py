"""Process-only ACK/RESULT engineering comparison; never install gateway code.

Runs the existing two-symbol ownership/cleanup runner. Does not prove ten-entry
capacity, actual partial conditional fills, or economic performance.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from unittest.mock import patch


def sender(response):
    if response not in ('ACK', 'RESULT'):
        raise ValueError('exact_entry_response_required')
    def send(gateway, request):
        return gateway.client.submit_order(dict(request, newOrderRespType=response))
    return send


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--response', choices=('ACK','RESULT'), required=True)
    parser.add_argument('--installed-backup', type=Path, required=True)
    args=parser.parse_args()
    import tools
    tools.__path__=[str(Path(__file__).resolve().parent), *tools.__path__]
    from tools.successor_writer_namespace import require_manager_namespace
    require_manager_namespace()
    from tools.test_successor_parallel_demo import main as established, ROOT
    from tools.profile_successor_capacity_demo import Timing
    from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway
    boundaries=('execution_layer_v4/successor_demo_gateway_v2.py',
                'execution_layer_v4/src/successor_dispatch_v2.py',
                'execution_layer_v4/config/settings.json')
    def hashes():
        return {name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in boundaries}
    before=hashes(); timing=Timing(); original_argv=sys.argv[:]
    reports=ROOT/'research_lab/reports'
    existing=set(reports.glob('successor_parallel_demo_*.json'))
    sys.argv=[sys.argv[0], '--installed-backup', str(args.installed_backup)]
    try:
        with patch.object(DemoGateway, 'submit_entry', timing.wrap(
                'ENTRY_POST', sender(args.response), lambda a,k:a[0].get('symbol'))):
            established()
    finally:
        sys.argv=original_argv
        created=sorted(set(reports.glob('successor_parallel_demo_*.json'))-existing)
        proof=dict(response=args.response, events=timing.events, dropped=timing.dropped,
            runner_reports=[str(p) for p in created], original_hashes=before,
            final_hashes=hashes(), canonical_sources_unchanged=before==hashes(),
            process_only=True, actual_capacity_proven=False, overall_goal_complete=False)
        output=reports/('successor_entry_response_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
        with output.open('x') as stream:json.dump(proof,stream,indent=2)
        print(json.dumps(dict(experiment_report=str(output), response=args.response,
            entry_posts=len(timing.events), canonical_sources_unchanged=proof['canonical_sources_unchanged'])),flush=True)


if __name__=='__main__':main()
