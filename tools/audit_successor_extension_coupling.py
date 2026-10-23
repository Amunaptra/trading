"""Exact diagnostic of risk-normalized extension's structural tautology.

No replacement threshold, entry rule, or economic cure is implemented here.
"""
import argparse,hashlib,json
from collections import defaultdict
from decimal import Decimal as D
from pathlib import Path

INVENTORY_SHA='de2fa0984869c7dbdcf1b13c24e400248100af6f5cf62c7363bf81cb239c406c'

def measure(candidate):
    p=candidate['result'];side=candidate['side']
    if side not in ('long','short'):raise ValueError('invalid_side')
    sign=D(1 if side=='long' else -1)
    entry,level,stop=(D(str(p[k])) for k in ('signal_reference','frozen_breakout_level','stop_price'))
    if not all(x.is_finite() and x>0 for x in (entry,level,stop)):
        raise ValueError('invalid_price')
    displacement=sign*(entry-level);risk=sign*(entry-stop);anchor=sign*(level-stop)
    if displacement<=0 or risk<=0:raise ValueError('invalid_direction_geometry')
    if risk!=displacement+anchor:raise ValueError('geometry_identity')
    extension=displacement/risk
    if abs(extension-D(str(p['entry_extension_r'])))>D('1e-10'):
        raise ValueError('native_extension_mismatch')
    return dict(candidate=candidate['candidate_id'],side=side,route=p['route'],
                status=p['status'],entry=str(entry),level=str(level),stop=str(stop),
                displacement=str(displacement),risk_distance=str(risk),
                level_to_stop=str(anchor),extension_r=str(extension),
                displacement_pct_of_level=str(100*displacement/level),
                stop_on_opposite_side_of_level=anchor>=0,
                ceiling_one_automatically_satisfied=anchor>=0 and extension<=1,
                freshness_inference='NOT_IDENTIFIED_BY_RISK_NORMALIZED_EXTENSION')

def analyze(controls):
    rows=[measure(c) for c in controls];cells=defaultdict(list)
    for r in rows:cells[(r['side'],r['route'])].append(r)
    groups=[]
    for (side,route),sub in sorted(cells.items()):
        groups.append(dict(side=side,route=route,count=len(sub),
                          tautology_count=sum(r['ceiling_one_automatically_satisfied'] for r in sub),
                          maximum_extension_r=str(max(D(r['extension_r']) for r in sub)),
                          maximum_displacement_pct=str(max(D(r['displacement_pct_of_level']) for r in sub))))
    return dict(rows=rows,groups=groups)

def main():
    p=argparse.ArgumentParser()
    for k in ('inventory','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    raw=a.inventory.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=INVENTORY_SHA:raise ValueError('pinned_inventory')
    inv=json.loads(raw)
    controls=[c for c in inv['patterns'] if c['result'].get('pattern_observed') is True]
    if len(controls)!=2286 or len({c['candidate_id'] for c in controls})!=2286:
        raise ValueError('original2286_required')
    result=dict(schema='SuccessorExtensionCouplingAuditV1',runtime_authority='NONE',
                economic_cure='OPEN',inventory_sha256=INVENTORY_SHA,**analyze(controls))
    with a.output.open('x',encoding='utf-8',newline='\n') as f:json.dump(result,f,sort_keys=True,indent=2)
    print(json.dumps(dict(terminal=True,groups=result['groups'])))

if __name__=='__main__':main()
