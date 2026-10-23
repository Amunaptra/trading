"""Bounded whole14 Public Last paths; no financial or runtime authority."""
from decimal import Decimal as D
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time

BASE=Path(__file__).resolve().parents[1]
PIN='bf1b1a7bd690fbf473caf3459ab820a26afe54d525cdfe67835a74cce47979c6'


def classify(trades, *, start, end, side, level):
    if (side not in ('long','short') or type(start)is not int or type(end)is not int
            or not 0<=start<=end or end-start>=15000 or isinstance(level,bool)):
        raise ValueError('window_identity')
    level=D(str(level))
    if not level.is_finite() or level<=0:raise ValueError('level_invalid')
    if not isinstance(trades,list) or len(trades)>1000:raise ValueError('response_bound')
    prior=None;inside=[]
    for row in trades:
        if (type(row.get('a'))is not int or type(row.get('T'))is not int
                or not start<=row['T']<=end):raise ValueError('trade_clock_identity')
        if prior is not None and (row['a']<=prior['a'] or row['T']<prior['T']):
            raise ValueError('trade_order_identity')
        price,quantity=D(row['p']),D(row['q'])
        if any(not n.is_finite() or n<=0 for n in (price,quantity)):raise ValueError('trade_price_quantity')
        if (price<=level if side=='long' else price>=level):inside.append(row)
        prior=row
    quality='EMPTY_UNKNOWN' if not trades else 'SATURATED_UNKNOWN' if len(trades)==1000 else 'OBSERVED_NON_SATURATED'
    if quality!='OBSERVED_NON_SATURATED':return dict(quality=quality,trade_count=len(trades),assessment='UNKNOWN')
    return dict(quality=quality,trade_count=len(trades),
        assessment='INSIDE_LEVEL_OBSERVED' if inside else 'NOT_OBSERVED_IN_RETURNED_TRADES',
        first_trade_ms=trades[0]['T'],last_trade_ms=trades[-1]['T'],
        first_inside_ms=inside[0]['T'] if inside else None,inside_trade_count=len(inside),
        latest_trade_inside=(D(trades[-1]['p'])<=level if side=='long' else D(trades[-1]['p'])>=level),
        tail_gap_to_recorded_fill_ms=end-trades[-1]['T'],causal_latency_effect_proved=False)


def main():
    source=BASE/'research_lab/reports/successor_fresh14_source_review_20261017_v1.json'
    protocol=BASE/'docs/arch/cpc_successor_v1/SignalToFillPublicPathDiagnosticV1.md'
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    if sha(source)!=PIN:raise ValueError('whole14_source_pin')
    cohort=json.loads(source.read_bytes())['rows']
    if len(cohort)!=14 or len({r['candidate'] for r in cohort})!=14:raise ValueError('whole14_unique')
    node=shutil.which('node')
    cli=Path('C:/Users/stech-pc2/AppData/Roaming/npm/node_modules/@binance/binance-cli/dist/index.mjs')
    if not node or not cli.is_file():raise ValueError('installed_cli')
    directory=BASE/'data_lake/research/successor_signal_to_fill_20261017_local'
    directory.mkdir(exist_ok=True)
    target=directory/'observations_v1.json'
    if target.exists():raise ValueError('existing_output_requires_process_audit')
    state=dict(state='RUNNING',source_sha256=PIN,protocol_sha256=sha(protocol),
        implementation_sha256=sha(Path(__file__)),cli_sha256=sha(cli),rows=[],
        expected_candidates=14,cli_invocations=0,exact_http_attempt_count_unknown=True,
        signed_requests=0,financial_writes=0,runtime_changes=0)
    def save():
        body=json.dumps(state,indent=2,sort_keys=True,allow_nan=False)
        if len(body.encode())>32*1024**2:raise ValueError('checkpoint_bound')
        pending=target.with_suffix('.pending');pending.write_text(body,encoding='utf-8');pending.replace(target)
    save()
    for item in sorted(cohort,key=lambda r:(r['signal_close_ms'],r['symbol'])):
        start,end=item['signal_close_ms']+1,item['entry_fill_ms']
        classify([],start=start,end=end,side=item['side'],level=item['frozen_level'])
        args=['request','GET','https://fapi.binance.com/fapi/v1/aggTrades','--symbol',item['symbol'],
              '--startTime',str(start),'--endTime',str(end),'--limit','1000']
        row=dict(candidate=item['candidate'],symbol=item['symbol'],side=item['side'],outcome=item['outcome'],
                 start_ms=start,end_ms=end,level=item['frozen_level'],cli_arguments=args)
        state['cli_invocations']+=1
        try:
            done=subprocess.run([node,str(cli),*args],capture_output=True,text=True,encoding='utf-8',timeout=25)
            if done.returncode:
                row['stderr']=done.stderr[:1500];raise ValueError('CLI_FAILED_NO_OUTER_RETRY')
            if len(done.stdout.encode())>2*1024**2:raise ValueError('raw_response_bound')
            trades=json.loads(done.stdout)
            row.update(classify(trades,start=start,end=end,side=item['side'],level=item['frozen_level']))
            row['trades']=trades
        except (ValueError,KeyError,TypeError,ArithmeticError,subprocess.TimeoutExpired) as exc:
            row.update(quality='UNAVAILABLE',error=str(exc));state['rows'].append(row)
            state['state']='STOPPED_UNAVAILABLE';save();print(json.dumps(dict(state=state['state'],row=row)),flush=True);return
        state['rows'].append(row);save()
        print(json.dumps(dict(completed=len(state['rows']),expected=14,symbol=row['symbol'],quality=row['quality'],
                              assessment=row['assessment'])),flush=True)
        time.sleep(1.5)
    state['state']='COMPLETE';save()


if __name__=='__main__':main()
