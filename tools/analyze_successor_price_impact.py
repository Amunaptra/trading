"""Past-only price/flow response evidence, not a source admission policy."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean

FLOW_SHA = '3e269fc086d381b531876ec231ad27379630f88dec2110704de112dc8e5c1eba'
FIVE = 300000


def regress(x, y, current_x, current_y, sign):
    if len(x) != 60 or len(y) != 60 or sign not in (-1, 1):
        raise ValueError('regression_contract')
    if not all(math.isfinite(v) for v in (*x, *y, current_x, current_y)):
        raise ValueError('nonfinite_feature')
    mx, my = fmean(x), fmean(y)
    dx = [v-mx for v in x]
    variance = math.fsum(v*v for v in dx)
    if variance == 0:
        raise ValueError('NO_VARIATION_QUOTE_FLOW')
    slope = math.fsum(a*(b-my) for a, b in zip(dx, y))/variance
    intercept = my-slope*mx
    pred = intercept+slope*current_x
    sse = math.fsum((b-(intercept+slope*a))**2 for a, b in zip(x, y))
    sst = math.fsum((b-my)**2 for b in y)
    result = dict(slope_bp=slope, intercept_bp=intercept, historical_r2=1-sse/sst if sst else None,
        predicted_signal_response_bp=pred, signed_signal_response_bp=sign*current_y,
        signed_signal_residual_bp=sign*(current_y-pred),
        signed_flow_component_bp=sign*slope*current_x,
        interpretation='DESCRIPTIVE_RESPONSE_NOT_CAUSAL_ALPHA_OR_FUTURE_RETURN')
    if not all(v is None or math.isfinite(v) for k, v in result.items() if k != 'interpretation'):
        raise ValueError('nonfinite_regression')
    return result


def features(candidate, bars, index):
    if index < 61 or candidate['side'] not in ('long', 'short'):
        raise ValueError('causal_history_or_side')
    selected = bars[index-61:index+1]
    if len(selected) != 62 or any(b['close_time']-a['close_time'] != FIVE for a,b in zip(selected, selected[1:])):
        raise ValueError('causal_history_gap')
    signal = selected[-1]
    if signal['close_time'] != candidate['signal_close_time'] or float(signal['close']) != candidate['reference']:
        raise ValueError('signal_identity_or_reference')
    history = selected[1:-1]
    scale = fmean(float(b['quote_volume']) for b in history)
    if scale <= 0: raise ValueError('ZERO_HISTORY_QUOTE_VOLUME')
    flow = lambda b: float(2*b['taker_buy_quote_volume']-b['quote_volume'])/scale
    x = [flow(b) for b in history]
    y = [10000*math.log(float(b['close'])/float(a['close'])) for a,b in zip(selected[:-2], history)]
    sx = flow(signal)
    sy = 10000*math.log(float(signal['close'])/float(selected[-2]['close']))
    sign = 1 if candidate['side'] == 'long' else -1
    measured = regress(x,y,sx,sy,sign)
    return dict(quality='OBSERVED_PAST_ONLY_RESPONSE', history_start=selected[0]['close_time'],
        fit_first_return_close=history[0]['close_time'], fit_last_return_close=history[-1]['close_time'],
        signal_close=signal['close_time'], quote_volume_scale=scale,
        signal_quote_volume_ratio=float(signal['quote_volume'])/scale,
        replay_inputs=dict(x_history=x, return_history_bp=y, signal_x=sx, signal_return_bp=sy, sign=sign),
        **measured)


def main():
    from tools.analyze_successor_historical_aggressor_flow import archive
    parser = argparse.ArgumentParser()
    for k in ('root','flow','contract','output'): parser.add_argument('--'+k,type=Path,required=True)
    args = parser.parse_args()
    if args.output.exists(): raise ValueError('immutable_output_exists')
    raw = args.flow.read_bytes()
    if len(raw)>64*1024**2 or hashlib.sha256(raw).hexdigest()!=FLOW_SHA:
        raise ValueError('flow_pin_or_size')
    source = json.loads(raw)
    candidates = [r for r in source['rows'] if r['first_eligible_per_hour_side']]
    if len(candidates)!=6401: raise ValueError('population_count')
    ids={(r['symbol'],r['side'],r['signal_close_time']) for r in candidates}
    if len(ids)!=len(candidates): raise ValueError('population_duplicate')
    rows=[];proof=[]
    for p in source['proofs']:
        symbol=p['symbol']
        bars, checks = archive(args.root,symbol,p['archives'])
        clocks={b['close_time']:i for i,b in enumerate(bars)}
        for c in (r for r in candidates if r['symbol']==symbol):
            try:
                f=features(c,bars,clocks[c['signal_close_time']])
            except (ValueError,KeyError,OverflowError) as exc:
                f=dict(quality='UNKNOWN',reason=str(exc))
            rows.append(dict(symbol=symbol,side=c['side'],signal_close_time=c['signal_close_time'],
                decision_time=c['decision_time'],route=c['route'],month=c['month'],features=f))
        proof.append(dict(symbol=symbol,archives=checks))
        print(json.dumps(dict(completed_symbol=symbol,rows_so_far=len(rows))),flush=True)
    if len(rows)!=6401 or {(r['symbol'],r['side'],r['signal_close_time']) for r in rows}!=ids:
        raise ValueError('population_lost')
    rows.sort(key=lambda r:(r['signal_close_time'],r['symbol'],r['side']))
    result=dict(rows=rows,counts=dict(Counter(r['features']['quality'] for r in rows)),
        unknown_reasons=dict(Counter(r['features'].get('reason') for r in rows if r['features']['quality']=='UNKNOWN')),
        proofs=proof,flow_sha256=FLOW_SHA,contract_sha256=hashlib.sha256(args.contract.read_bytes()).hexdigest(),
        implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        runtime_authority='NONE',financial_writes=0,exchange_requests=0,economic_validation=False,
        admission_policy_implemented=False,future_labels_consumed=False)
    with args.output.open('x',encoding='utf-8') as out: json.dump(result,out,sort_keys=True,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','proofs')}),flush=True)


if __name__=='__main__': main()
