"""Compare component attributions only on identical complete native candidates."""
from decimal import Decimal as D
from statistics import mean

def compare(btc,peers):
    a={r['candidate']:r for r in btc['rows']};b={r['candidate']:r for r in peers['rows']}
    if len(a)!=len(btc['rows']) or len(b)!=len(peers['rows']) or a.keys()!=b.keys():raise ValueError('full_identity_mismatch')
    for cid in a:
        for k in ('symbol','side','outcome','net'):
            if a[cid][k]!=b[cid][k]:raise ValueError('original_identity_changed:'+k)
    result=[]
    for side in ('all','long','short'):
        for outcome in ('all','stop','profit_lock','tp1'):
            cohort=[cid for cid in a if (side=='all' or a[cid]['side']==side) and (outcome=='all' or a[cid]['outcome']==outcome)]
            for horizon in ('fixed120m','last_complete_before_actual_exit'):
                matched=[]
                for cid in cohort:
                    x=a[cid].get('paths',{}).get(horizon,{});y=b[cid].get('paths',{}).get(horizon,{})
                    if x.get('quality')!='COMPLETE_CLOSED_PUBLIC_PATH' or y.get('quality')!='COMPLETE_CLOSED_PUBLIC_PATH':continue
                    if D(x['signed_own_fraction'])!=D(y['signed_own_fraction']):raise ValueError('own_path_changed')
                    matched.append((cid,x,y))
                fields={'own':(1,'signed_own_fraction'),'btc_component':(1,'signed_btc_component_fraction'),
                        'peer_component':(2,'signed_peer_component_fraction'),
                        'btc_remainder':(1,'descriptive_remainder_fraction'),
                        'peer_remainder':(2,'descriptive_remainder_fraction')}
                means={label:str(mean(D(pair[index][field]) for pair in matched)) if matched else None
                       for label,(index,field) in fields.items()}
                result.append(dict(side=side,outcome=outcome,horizon=horizon,denominator=len(cohort),common_complete=len(matched),
                    common_candidate_ids=[cid for cid,x,y in matched],means=means))
    return result
