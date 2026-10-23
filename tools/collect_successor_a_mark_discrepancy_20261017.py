"""One declared anonymous Demo Mark drill-down; no profile/order mutation."""
import json
import os
from pathlib import Path
import shutil
import subprocess

from tools.collect_successor_post_clock_public_mark_20261017 import BASE,PACK,PIN,sha,safe_text
from tools.collect_successor_same_clock_public import validate


def main():
    output=PACK/'a_demo_mark_observations_v1.json'
    if output.exists():raise ValueError('immutable_output_exists_no_refetch')
    epoch_raw=(PACK/'capture_v1.json').read_bytes()
    if sha(epoch_raw)!=PIN:raise ValueError('frozen_epoch')
    public_raw=(PACK/'public_mark_observations_v1.json').read_bytes();public=json.loads(public_raw)
    if public['state']!='COMPLETE' or len(public['rows'])!=8 or public['cohort_sha256']!=PIN:raise ValueError('whole_public_phase_first')
    selected=[r for r in json.loads(epoch_raw)['owners'] if r['canonical']['symbol']=='AUSDT']
    if len(selected)!=1:raise ValueError('exact_declared_A_case')
    item=selected[0];prior=next(r for r in public['rows'] if r['candidate']==item['candidate'])
    args=['request','GET','https://demo-fapi.binance.com/fapi/v1/markPriceKlines','--symbol','AUSDT',
          '--interval','1m','--startTime',str(prior['start_ms']),'--endTime',str(prior['end_ms']),'--limit','100']
    cli=Path('C:/Users/stech-pc2/AppData/Roaming/npm/node_modules/@binance/binance-cli/dist/index.mjs')
    node=shutil.which('node')
    if not node or not cli.is_file():raise ValueError('installed_cli')
    protocol=BASE/'docs/arch/cpc_successor_v1/AProtectiveMarkDiscrepancyDiagnosticV1.md'
    state=dict(candidate=item['candidate'],symbol='AUSDT',cohort_sha256=PIN,public_capture_sha256=sha(public_raw),
               protocol_sha256=sha(protocol.read_bytes()),runner_sha256=sha(Path(__file__).read_bytes()),
               cli_sha256=sha(cli.read_bytes()),cli_arguments=args,cli_invocations=1,exact_http_attempt_count_unknown=True,
               price_type='MARK_PRICE',market_environment='binance_futures_demo',signed_requests=0,
               exchange_writes=0,financial_writes=0,runtime_changes=0,ok=False)
    child=os.environ.copy();child['BINANCE_API_ENV']='demo'
    for name in ('BINANCE_API_KEY','BINANCE_SECRET_KEY'):child.pop(name,None)
    try:
        done=subprocess.run([node,str(cli),*args],env=child,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                            text=True,encoding='utf-8',timeout=25)
        state.update(returncode=done.returncode,stdout_sha256=sha(done.stdout.encode()),
                     stderr_sha256=sha(done.stderr.encode()),stderr_redacted=safe_text(done.stderr))
        if done.returncode:raise ValueError('CLI_FAILED_NO_OUTER_RETRY')
        if len(done.stdout)>2*1024**2:raise ValueError('response_bound')
        state['bars']=validate(json.loads(done.stdout),prior['start_ms'],prior['end_ms'])
        if len(state['bars'])>100:raise ValueError('row_bound')
        state['ok']=True
    except (ValueError,subprocess.TimeoutExpired) as error:state['error']=safe_text(str(error))
    with output.open('x') as stream:json.dump(state,stream,sort_keys=True,indent=2)
    print(json.dumps(dict(ok=state['ok'],rows=len(state.get('bars',[])),error=state.get('error'),cli_invocations=1)))


if __name__=='__main__':main()
