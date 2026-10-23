"""Full output cross-platform comparison: financial decisions/identities exact."""
import argparse
import hashlib
import json
import math
from pathlib import Path


def compare(a,b):
    audit=dict(nonidentical_float_values=0,max_absolute_difference=0.,
        absolute_tolerance=1e-8,relative_tolerance=1e-12)
    def visit(x,y,path):
        if type(x)!=type(y):raise ValueError('type:'+path)
        if isinstance(x,dict):
            if x.keys()!=y.keys():raise ValueError('keys:'+path)
            for k in x:visit(x[k],y[k],path+'/'+k)
        elif isinstance(x,list):
            if len(x)!=len(y):raise ValueError('length:'+path)
            for i,(l,r) in enumerate(zip(x,y)):visit(l,r,path+'/'+str(i))
        elif isinstance(x,float):
            if not math.isfinite(x) or not math.isfinite(y):raise ValueError('nonfinite:'+path)
            if x!=y:
                audit['nonidentical_float_values']+=1
                audit['max_absolute_difference']=max(audit['max_absolute_difference'],abs(x-y))
                if not math.isclose(x,y,abs_tol=1e-8,rel_tol=1e-12):raise ValueError('float:'+path)
        elif x!=y:raise ValueError('exact:'+path)
    visit(a,b,'')
    if a['opportunities']!=6401 or len(a['predictions'])!=6401:raise ValueError('population')
    margins=[abs(r['predicted_stress_bp']) for r in a['predictions'] if r['predicted_stress_bp'] is not None]
    return dict(audit,opportunities=6401,all_decisions_identities_membership_exact=True,
        minimum_absolute_prediction_bp=min(margins),all_output_leaves_compared=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('nas',type=Path);p.add_argument('local',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();nas=a.nas.read_bytes();local=a.local.read_bytes()
    r=compare(json.loads(nas),json.loads(local))
    r.update(nas_sha256=hashlib.sha256(nas).hexdigest(),local_sha256=hashlib.sha256(local).hexdigest())
    with a.output.open('x',encoding='utf-8') as out:json.dump(r,out,sort_keys=True,indent=2)
    print(json.dumps(r))


if __name__=='__main__':main()
