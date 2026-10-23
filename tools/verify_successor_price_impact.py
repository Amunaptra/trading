"""Independent arithmetic replay of all sealed vectors, not a raw-archive audit."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from tools.analyze_successor_price_impact import regress,FIVE,FLOW_SHA


def verify(result, flow):
    expected={(r['symbol'],r['side'],r['decision_time'],r['signal_close_time'])
              for r in flow['rows'] if r['first_eligible_per_hour_side']}
    seen=set();nonidentical=0;max_absolute_difference=0.0
    for row in result['rows']:
        key=tuple(row[k] for k in ('symbol','side','decision_time','signal_close_time'))
        if key in seen or key not in expected: raise ValueError('membership')
        seen.add(key)
        f=row['features']
        if f['quality']=='UNKNOWN': continue
        x=f['replay_inputs']
        if not (f['history_start']+FIVE==f['fit_first_return_close']
                and f['fit_first_return_close']+59*FIVE==f['fit_last_return_close']
                and f['fit_last_return_close']+FIVE==f['signal_close']==row['signal_close_time']):
            raise ValueError('causal_clock')
        if x['sign']!=(1 if row['side']=='long' else -1): raise ValueError('side')
        replay=regress(x['x_history'],x['return_history_bp'],x['signal_x'],x['signal_return_bp'],x['sign'])
        for k,v in replay.items():
            previous=f[k]
            if previous==v:continue
            if not isinstance(v,float) or not isinstance(previous,float):raise ValueError('arithmetic_replay:'+k)
            nonidentical+=1;difference=abs(previous-v)
            max_absolute_difference=max(max_absolute_difference,difference)
            if not math.isclose(previous,v,rel_tol=2e-13,abs_tol=1e-11):
                raise ValueError('arithmetic_replay:'+k+':'+repr((previous,v,difference)))
    if seen!=expected or len(seen)!=6401: raise ValueError('missing_population')
    if (result['future_labels_consumed'] is not False or result['admission_policy_implemented'] is not False
            or result['runtime_authority']!='NONE'): raise ValueError('authority_or_labels')
    return dict(rows=len(seen),all_arithmetic_within_declared_precision=True,
        nonidentical_float_values=nonidentical,max_absolute_difference=max_absolute_difference,
        relative_tolerance=2e-13,absolute_tolerance=1e-11,
        raw_archives_independently_replayed=False)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('result',type=Path);p.add_argument('flow',type=Path)
    a=p.parse_args();raw=a.flow.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=FLOW_SHA: raise ValueError('flow_pin')
    result_raw=a.result.read_bytes();r=json.loads(result_raw)
    print(json.dumps(dict(**verify(r,json.loads(raw)),result_sha256=hashlib.sha256(result_raw).hexdigest())))


if __name__=='__main__':main()
