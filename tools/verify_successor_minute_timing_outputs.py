"""Independent sealed-output identities/arithmetic; not raw-tape path replay."""
import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path


def verify(directory):
    manifest=json.loads((directory/'manifest.json').read_bytes())
    if not manifest['all_symbols_complete'] or len(manifest['results'])!=10:
        raise ValueError('incomplete_scope')
    symbols=set(); total=0; plans=0; states=Counter(); clocks={}
    for item in manifest['results']:
        symbol=item['symbol']
        if symbol in symbols:raise ValueError('duplicate_symbol')
        symbols.add(symbol)
        body=(directory/(symbol+'.json')).read_bytes()
        if hashlib.sha256(body).hexdigest()!=item['sha256']:raise ValueError('file_pin')
        data=json.loads(body); rows=data['rows']; identities=set()
        if data['symbol']!=symbol or len(rows)!=14322 or item['arms']!=14322:
            raise ValueError('symbol_scope')
        for r in rows:
            at=r['decision_time']; key=(r['side'],at)
            if r['symbol']!=symbol or key in identities or at%3600000!=3599999:
                raise ValueError('arm_identity')
            identities.add(key)
            if r['arm_state']!='ARMED':continue
            if set(r['branches'])!={'MINUTE','WAIT_SAME_STOP','LEGACY5M'}:
                raise ValueError('branch_scope')
            for name,b in r['branches'].items():
                p=b['plan']; path=b['path']; states[(name,path['state'])]+=1
                if p is None:
                    if path['state']!='NO_ENTRY' or path['gross_bp'] is not None or path['stress_bp'] is not None:
                        raise ValueError('nonentry_payoff')
                    continue
                plans+=1
                clock=p['signal_close']
                if p['side']!=r['side'] or not at<clock<=at+3600000 or clock%60000!=59999:
                    raise ValueError('causal_entry_clock')
                if name!='MINUTE' and clock%300000!=299999:raise ValueError('parent_close')
                sign=Decimal(1 if r['side']=='long' else -1)
                entry,stop,target,risk=map(Decimal,(p['entry'],p['stop'],p['target'],p['risk']))
                if risk<=0 or risk!=sign*(entry-stop) or target!=entry+sign*2*risk:
                    raise ValueError('geometry_arithmetic')
                exit_clock=path['exit_close']
                if exit_clock is not None and not clock<exit_clock<=clock+86400000:
                    raise ValueError('forward_exit_clock')
                gross,stress=path['gross_bp'],path['stress_bp']
                if gross is not None:
                    if not math.isfinite(gross) or not math.isclose(stress,gross-10,abs_tol=1e-10):
                        raise ValueError('stress_arithmetic')
                    if path['state'] in ('STOP_FIRST','TARGET_FIRST'):
                        terminal=stop if path['state']=='STOP_FIRST' else target
                        expected=float(sign*(terminal-entry)/entry*10000)
                        if not math.isclose(gross,expected,rel_tol=1e-12,abs_tol=1e-10):
                            raise ValueError('barrier_payoff')
                elif stress is not None:raise ValueError('unknown_payoff')
            a,w=(r['branches'][name]['plan'] for name in ('MINUTE','WAIT_SAME_STOP'))
            if w is not None:
                if a is None or w['stop']!=a['stop'] or w['signal_close']!=((a['signal_close']//300000)+1)*300000-1:
                    raise ValueError('controlled_wait')
        for side in ('long','short'):
            selected=sorted(at for s,at in identities if s==side)
            if len(selected)!=7161 or any(b-a!=3600000 for a,b in zip(selected,selected[1:])):
                raise ValueError('hour_population_gap')
        clocks[symbol]=dict(arms=len(rows),first=min(at for s,at in identities),last=max(at for s,at in identities))
        total+=len(rows)
    return dict(arms=total,plans=plans,symbols=clocks,states={f'{b}:{s}':n for (b,s),n in sorted(states.items())},
        sealed_output_identity_and_arithmetic='PASS',raw_path_independent_replay=False,
        economic_validation=False,runtime_authority='NONE')


def main():
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    result=verify(a.directory)
    result['verifier_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    with a.output.open('x',encoding='utf-8') as out:json.dump(result,out,indent=2,sort_keys=True)
    print(json.dumps(result))


if __name__=='__main__':main()
