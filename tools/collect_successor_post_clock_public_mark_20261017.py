"""Sealed-eight, unsigned PUBLIC MARK acquisition; no order/profile mutation."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time

from tools.collect_successor_same_clock_public import validate

BASE=Path(__file__).resolve().parents[1]
PACK=BASE/'data_lake/research/successor_post_clock_epoch_20261017_v1'
PROTOCOL=BASE/'docs/arch/cpc_successor_v1/PostClockPublicMarkBasisDiagnosticV1.md'
DEST=PACK/'public_mark_observations_v1.json'
PIN='0fae1969808df0c6528e84355f402bf2d646fe3a539cd55611f5f81892f92de3'


def sha(raw):return hashlib.sha256(raw).hexdigest()


def safe_text(text):
    text=re.sub(r'(?i)(api[_-]?key|secret|signature|authorization)([\s"\':=]+)[^\s,}\]]+',r'\1\2[REDACTED]',text)
    return re.sub(r'[A-Za-z0-9_+/=-]{40,}','[OPAQUE_REDACTED]',text)[:2000]


def main():
    raw=(PACK/'capture_v1.json').read_bytes()
    if sha(raw)!=PIN:raise ValueError('frozen_epoch_pin')
    cohort=json.loads(raw);owners=cohort['owners']
    if len(owners)!=8 or len({r['candidate'] for r in owners})!=8:raise ValueError('whole_eight_owners')
    if DEST.exists():raise ValueError('immutable_output_exists_inspect_handle_no_refetch')
    node=shutil.which('node');cli=Path('C:/Users/stech-pc2/AppData/Roaming/npm/node_modules/@binance/binance-cli/dist/index.mjs')
    if not node or not cli.is_file():raise ValueError('installed_cli_required')
    state=dict(state='RUNNING',cohort_sha256=PIN,protocol_sha256=sha(PROTOCOL.read_bytes()),
               runner_sha256=sha(Path(__file__).read_bytes()),cli_sha256=sha(cli.read_bytes()),
               rows=[],cli_invocations=0,exact_http_attempt_count_unknown=True,
               signed_requests=0,exchange_writes=0,runtime_changes=0,financial_writes=0,
               market_environment='binance_usdm_public',price_type='MARK_PRICE')
    def save():
        pending=DEST.with_suffix('.pending')
        pending.write_text(json.dumps(state,sort_keys=True,indent=2),encoding='utf-8');pending.replace(DEST)
    save()
    # No global environment or profile writes. This command never requests signing.
    child_env=os.environ.copy();child_env['BINANCE_API_ENV']='prod'
    for private in ('BINANCE_API_KEY','BINANCE_SECRET_KEY'):child_env.pop(private,None)
    for item in sorted(owners,key=lambda r:r['candidate']):
        owner=item['owner'];entry=owner['entry_order']['time']
        exits=owner.get('exit_orders') or [owner['exit_order']];exit_time=max(r['time'] for r in exits)
        start=entry//60000*60000;end=(exit_time//60000+1)*60000-1
        count=(end-start+1)//60000;symbol=owner['symbol']
        if not 1<=count<=100 or not re.fullmatch(r'[A-Z0-9]+USDT',symbol):raise ValueError('fixed_window_bound')
        args=['request','GET','https://fapi.binance.com/fapi/v1/markPriceKlines','--symbol',symbol,
              '--interval','1m','--startTime',str(start),'--endTime',str(end),'--limit','100']
        row=dict(candidate=item['candidate'],symbol=symbol,entry_ms=entry,exit_ms=exit_time,
                 start_ms=start,end_ms=end,cli_arguments=args,ok=False)
        state['cli_invocations']+=1
        try:
            done=subprocess.run([node,str(cli),*args],env=child_env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                text=True,encoding='utf-8',timeout=25)
            row.update(returncode=done.returncode,stdout_sha256=sha(done.stdout.encode()),
                       stderr_sha256=sha(done.stderr.encode()),stderr_redacted=safe_text(done.stderr))
            if done.returncode:raise ValueError('CLI_FAILED_NO_OUTER_RETRY')
            if len(done.stdout)>2*1024**2:raise ValueError('response_bound')
            parsed=json.loads(done.stdout)
            row['bars']=validate(parsed,start,end)
            if len(row['bars'])>100:raise ValueError('response_row_bound')
            row['ok']=True
        except (ValueError,subprocess.TimeoutExpired) as error:
            row['error']=safe_text(str(error));state['rows'].append(row)
            state['state']='STOPPED_UNAVAILABLE';save()
            print(json.dumps(dict(state=state['state'],completed=sum(r['ok'] for r in state['rows']),error=row['error'])),flush=True)
            return
        state['rows'].append(row);save()
        print(json.dumps(dict(completed=len(state['rows']),total=8,symbol=symbol)),flush=True)
        if len(state['rows'])<8:time.sleep(1.5)
    state['state']='COMPLETE';save()


if __name__=='__main__':main()
