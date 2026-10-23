"""Fixed28 endpoint seconds, unsigned Public CLI, bounded cold acquisition."""
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time

BASE=Path(__file__).resolve().parents[1]
DEST=BASE/'data_lake/research/successor_same_clock_public_20261016_local'


def validate(raw,start):
    if not isinstance(raw,list) or len(raw)>1000:
        raise ValueError('bounded_aggregate_list')
    previous=None
    for row in raw:
        if type(row.get('a')) is not int or type(row.get('T')) is not int or not start<=row['T']<=start+999:
            raise ValueError('aggregate_clock_identity')
        if previous and (row['a']<=previous['a'] or row['T']<previous['T']):
            raise ValueError('aggregate_order_unique')
        if any(not x.is_finite() or x<=0 for x in (D(row['p']),D(row['q']))):
            raise ValueError('aggregate_positive_finite')
        previous=row
    return 'EMPTY_UNKNOWN' if not raw else 'SATURATED_UNKNOWN' if len(raw)==1000 else 'OBSERVED_NON_SATURATED'


def main():
    paths=dict(protocol=BASE/'docs/arch/cpc_successor_v1/PublicDemoSecondClockDiagnosticV1.md',
               snapshot=BASE/'research_lab/reports/successor_current_loss_delta_20261016T1350_v1.json',
               cohort=BASE/'research_lab/reports/successor_fresh_closure_attribution_20261016T1350_v2.json')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    pins={k:sha(p) for k,p in paths.items()}
    if pins['snapshot']!='9ca0edc48ad51d0bddf0d6fa04e3b9520b78bc47aee80347721664692d5977be' or pins['cohort']!='dc3ae04117986745620fe2c5604787e0146c329b2c549f51f2cd5e2e6b729c00':
        raise ValueError('frozen28_identity')
    snapshot=json.loads(paths['snapshot'].read_bytes());cohort=json.loads(paths['cohort'].read_bytes())
    if len(cohort['rows'])!=28 or len({r['candidate'] for r in cohort['rows']})!=28:
        raise ValueError('whole28')
    endpoints=set()
    for r in cohort['rows']:
        o=snapshot['new_owners'][r['candidate']]
        for e in [o['entry_order'],*o['exit_progress']['exit_orders']]:
            endpoints.add((r['symbol'],int(e['updateTime'])//1000*1000))
    if len(endpoints)>64:
        raise ValueError('endpoint_resource_bound')
    node=shutil.which('node');cli=Path('C:/Users/stech-pc2/AppData/Roaming/npm/node_modules/@binance/binance-cli/dist/index.mjs')
    if not node or not cli.is_file():
        raise ValueError('installed_cli')
    target=DEST/'seconds_observations_v1.json'
    if target.exists():
        raise ValueError('immutable_output_exists_check_job_before_resume')
    state=dict(input_sha256=pins,implementation_sha256=sha(Path(__file__)),cli_sha256=sha(cli),
               state='RUNNING',rows=[],expected_endpoints=len(endpoints),cli_invocations=0,
               exact_http_attempt_count_unknown=True,signed_requests=0,financial_writes=0,runtime_changes=0)
    def save():
        body=json.dumps(state,sort_keys=True,indent=2,allow_nan=False)
        if len(body.encode())>32*1024**2:
            raise ValueError('output_bound')
        pending=target.with_suffix('.pending');pending.write_text(body,encoding='utf-8');pending.replace(target)
    save()
    for symbol,start in sorted(endpoints):
        args=['request','GET','https://fapi.binance.com/fapi/v1/aggTrades','--symbol',symbol,
              '--startTime',str(start),'--endTime',str(start+999),'--limit','1000']
        row=dict(symbol=symbol,second_ms=start,cli_arguments=args,quality='UNAVAILABLE')
        state['cli_invocations']+=1
        try:
            done=subprocess.run([node,str(cli),*args],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                text=True,encoding='utf-8',timeout=25)
            if done.returncode:
                row['stderr']=done.stderr[:1500];raise ValueError('CLI_FAILED_STOP_NO_OUTER_RETRY')
            if len(done.stdout)>2*1024**2:
                raise ValueError('response_bound')
            raw=json.loads(done.stdout);row['quality']=validate(raw,start);row['trades']=raw
        except (ValueError,subprocess.TimeoutExpired) as exc:
            row['error']=str(exc);state['rows'].append(row);state['state']='STOPPED_UNAVAILABLE';save()
            print(json.dumps(dict(state=state['state'],completed=len(state['rows']),error=str(exc))),flush=True)
            return
        state['rows'].append(row);save()
        print(json.dumps(dict(completed=len(state['rows']),total=len(endpoints),quality=row['quality'])),flush=True)
        time.sleep(1.5)
    state['state']='COMPLETE';save()


if __name__=='__main__':
    main()
