"""Bounded unsigned CLI Public-price acquisition for a sealed28-case cohort."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from decimal import Decimal as D

BASE=Path(__file__).resolve().parents[1]
DEST=BASE/'data_lake/research/successor_same_clock_public_20261016_local'


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def validate(raw,start,end):
    if not isinstance(raw,list) or len(raw)>1000:
        raise ValueError('bounded_price_list')
    by_time={}
    for b in raw:
        if not isinstance(b,list) or len(b)<7 or type(b[0]) is not int or type(b[6]) is not int:
            raise ValueError('minute_shape')
        if b[0]%60000 or b[6]!=b[0]+59999 or not start<=b[0]<=end or b[0] in by_time:
            raise ValueError('minute_clock_unique')
        op,hi,lo,cl=map(D,map(str,b[1:5]))
        if any(not v.is_finite() or v<=0 for v in (op,hi,lo,cl)) or lo>min(op,cl) or hi<max(op,cl):
            raise ValueError('finite_ohlc')
        by_time[b[0]]=b
    if sorted(by_time)!=list(range(start,end+1,60000)):
        raise ValueError('missing_minute_grid')
    return [by_time[t] for t in sorted(by_time)]


def main():
    paths=dict(protocol=BASE/'docs/arch/cpc_successor_v1/PublicDemoSameClockDiagnosticV1.md',
               snapshot=BASE/'research_lab/reports/successor_current_loss_delta_20261016T1350_v1.json',
               cohort=BASE/'research_lab/reports/successor_fresh_closure_attribution_20261016T1350_v2.json',
               seed=BASE/'research_lab/reports/successor_agt_public_price_minutes_20261016_v1.json')
    if sha(paths['snapshot'])!='9ca0edc48ad51d0bddf0d6fa04e3b9520b78bc47aee80347721664692d5977be' or sha(paths['cohort'])!='dc3ae04117986745620fe2c5604787e0146c329b2c549f51f2cd5e2e6b729c00':
        raise ValueError('sealed28_input_pins')
    snapshot=json.loads(paths['snapshot'].read_bytes());cohort=json.loads(paths['cohort'].read_bytes())
    if len(cohort['rows'])!=28 or len({r['candidate'] for r in cohort['rows']})!=28:
        raise ValueError('whole28_required')
    node=shutil.which('node')
    cli=Path('C:/Users/stech-pc2/AppData/Roaming/npm/node_modules/@binance/binance-cli/dist/index.mjs')
    if not node or not cli.is_file():
        raise ValueError('installed_cli_required')
    pins={k:sha(p) for k,p in paths.items()};impl=sha(Path(__file__))
    DEST.mkdir(parents=True,exist_ok=True);target=DEST/'observations_v1.json'
    if target.exists():
        raise ValueError('immutable_output_exists_inspect_job_before_any_resume')
    state=dict(input_sha256=pins,implementation_sha256=impl,cli_sha256=sha(cli),rows=[],
               cli_invocations=0,exact_http_attempt_count_unknown=True,financial_writes=0,
               signed_requests=0,runtime_changes=0,state='RUNNING')
    def save():
        body=json.dumps(state,sort_keys=True,indent=2,allow_nan=False)
        if len(body.encode())>32*1024**2:
            raise ValueError('output_bound')
        pending=target.with_suffix('.pending');pending.write_text(body,encoding='utf-8');pending.replace(target)
    save()
    seed=json.loads(paths['seed'].read_bytes())
    for r in sorted(cohort['rows'],key=lambda r:r['candidate']):
        cid=r['candidate'];o=snapshot['new_owners'][cid];entry=int(o['entry_order']['updateTime'])
        exits=o['exit_progress']['exit_orders'];finish=max(int(e['updateTime']) for e in exits)
        start=entry//60000*60000;end=(finish//60000+1)*60000-1;count=(end-start+1)//60000
        if not 1<=count<=1000:
            raise ValueError('cohort_minute_resource_bound')
        args=['request','GET','https://fapi.binance.com/fapi/v1/klines','--symbol',r['symbol'],
              '--interval','1m','--startTime',str(start),'--endTime',str(end),'--limit',str(count)]
        row=dict(candidate=cid,symbol=r['symbol'],start_ms=start,end_ms=end,cli_arguments=args,ok=False)
        try:
            if cid=='0ad49d9bf9472b748b3f0f9311ed85d01b1a77462f38f6a3083466b34344eda5':
                raw=[b for b in seed['bars'] if start<=b[0]<=end];row['source']='PRIOR_FIXED_AGT_CLI_STDOUT'
            else:
                state['cli_invocations']+=1
                done=subprocess.run([node,str(cli),*args],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                    text=True,encoding='utf-8',timeout=25)
                if done.returncode:
                    row['error']='CLI_FAILED';row['stderr']=done.stderr[:1500]
                    raise ValueError('cli_failed_stop_without_outer_retry')
                if len(done.stdout)>2*1024**2:
                    raise ValueError('response_bound')
                raw=json.loads(done.stdout);row['source']='UNSIGNED_PUBLIC_CLI'
            row['bars']=validate(raw,start,end);row['ok']=True
        except (ValueError,subprocess.TimeoutExpired) as exc:
            row['error']=str(exc);state['rows'].append(row);state['state']='STOPPED_UNAVAILABLE';save()
            print(json.dumps(dict(state=state['state'],completed=sum(x['ok'] for x in state['rows']),error=row['error'])),flush=True)
            return
        state['rows'].append(row);save()
        print(json.dumps(dict(completed=len(state['rows']),total=28,cli_invocations=state['cli_invocations'])),flush=True)
    state['state']='COMPLETE';save()


if __name__=='__main__':
    main()
