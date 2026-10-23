"""One fixed fastest-stop case, two anonymous Demo GETs, no runtime file write."""
import hashlib
import json
from pathlib import Path
import subprocess

STAGE = Path('/tmp/successor_cash_contract_20261016')
CASE = '0ad49d9bf9472b748b3f0f9311ed85d01b1a77462f38f6a3083466b34344eda5'

CHILD = r'''
import json,math,requests
from execution_layer_v4.src.successor_demo_dns_v2 import DemoDNSAdapter,DemoResolver
base='https://demo-fapi.binance.com'
session=requests.Session();session.trust_env=False
session.mount(base+'/',DemoDNSAdapter(DemoResolver()))
params=dict(symbol='AGTUSDT',interval='1m',startTime=1792143300000,endTime=1792143719999,limit=7)
results=[]
try:
    for path in ['/fapi/v1/markPriceKlines','/fapi/v1/klines']:
        response=session.get(base+path,params=params,timeout=(3,8),allow_redirects=False)
        row=dict(endpoint=base+path,params=params,http_status=response.status_code,ok=False)
        if response.status_code!=200:
            results.append(row);break
        raw=response.json()
        if not isinstance(raw,list) or len(raw)>7:raise ValueError('bounded_list')
        bars=[]
        for b in raw:
            if not isinstance(b,list) or len(b)<7:raise ValueError('bar_shape')
            if type(b[0]) is not int or type(b[6]) is not int or b[0]%60000 or b[6]!=b[0]+59999:raise ValueError('bar_clock')
            if not params['startTime']<=b[0]<=params['endTime']:raise ValueError('window')
            op,hi,lo,cl=map(float,b[1:5])
            if any(not math.isfinite(x) or x<=0 for x in (op,hi,lo,cl)) or lo>min(op,cl) or hi<max(op,cl):raise ValueError('ohlc')
            bars.append(dict(open_time=b[0],close_time=b[6],open=b[1],high=b[2],low=b[3],close=b[4]))
        if len({b['open_time'] for b in bars})!=len(bars):raise ValueError('duplicate')
        row.update(ok=True,bars=bars,complete_grid=sorted(b['open_time'] for b in bars)==list(range(params['startTime'],params['endTime']+1,60000)))
        results.append(row)
finally:session.close()
print(json.dumps(dict(rows=results,anonymous_demo_gets=len(results),signed_requests=0,financial_writes=0,runtime_writes=0)))
'''


def main():
    source = Path('/tmp/successor_impulse_origin_20261010/successor_current_loss_delta_20261016T1350_v1.json')
    raw = source.read_bytes(); cohort = json.loads(raw)
    row = next(r for r in cohort['new_rows'] if r['successor_candidate_id'] == CASE)
    owner = cohort['new_owners'][CASE]
    if row['symbol'] != 'AGTUSDT' or row['side'] != 'long' or row['outcome'] != 'stop':
        raise ValueError('fixed_case_identity')
    if int(owner['entry_order']['updateTime']) != 1792143608156 or int(owner['exit_progress']['exit_orders'][0]['updateTime']) != 1792143617071:
        raise ValueError('fixed_fill_clock')
    target = STAGE/'successor_agt_stop_clock_20261016_v1.json'
    if target.exists():
        raise ValueError('immutable_result_exists')
    done = subprocess.run(['docker','exec','-i','-w','/srv/ai-server/trading',
                           'ix-trading-v4-manager-1','python','-'], input=CHILD.encode(),
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=45)
    if done.returncode != 0 or len(done.stdout)>65536:
        raise RuntimeError('anonymous_child_failed:'+str(done.returncode)+':'+done.stderr.decode()[:250])
    result = json.loads(done.stdout)
    result.update(candidate=CASE,cohort_sha256=hashlib.sha256(raw).hexdigest(),
                  implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  prior_cli_transport='REQUEST_FAILED_AFTER_3_RETRIES_NO_RESPONSE',
                  role='MINUTE_BOUNDS_NOT_SUBSECOND_TRIGGER_PROOF')
    with target.open('x') as out:
        json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
