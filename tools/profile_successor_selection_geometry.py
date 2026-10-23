"""Exploratory geometry description within frozen paired cells; no cutoff fit."""
import argparse,hashlib,json
from decimal import Decimal as D
from pathlib import Path
from statistics import mean

def profile(inventory,paths):
    originals={(x['candidate_id'],json.dumps(x['versions'],sort_keys=True)):x['result'] for x in inventory['patterns'] if x['result'].get('pattern_observed') is True}
    output=[]
    for pair in paths['paired']:
        for side in ('long','short'):
            cells=[c for c in pair['cells'] if c['side']==side]
            for state in (pair['selected'],pair['waiting']):
                values=[]
                for cell in cells:
                    rows=[r for r in paths['rows'] if r['close_time']==cell['close_time'] and r['side']==side and r['versions']==cell['versions'] and r[pair['field']]==state]
                    if not rows:raise ValueError('empty_original_cell')
                    source=[originals[(r['candidate_id'],json.dumps(r['versions'],sort_keys=True))] for r in rows]
                    rooms=[D(str(p['remaining_target_space_r'])) for p in source if p['remaining_target_space_r'] is not None]
                    values.append(dict(close_time=cell['close_time'],candidate_ids=[r['candidate_id'] for r in rows],
                        risk_fraction=str(mean(D(str(p['risk_distance']))/D(str(p['signal_reference'])) for p in source)),
                        extension_r=str(mean(D(str(p['entry_extension_r'])) for p in source)),
                        room_r=str(mean(rooms)) if rooms else None,room_missing=len(source)-len(rooms)))
                output.append(dict(layer=pair['field'],side=side,state=state,cells=values,
                    means={k:str(mean(D(v[k]) for v in values if v[k] is not None)) if any(v[k] is not None for v in values) else None for k in ('risk_fraction','extension_r','room_r')}))
    return output

def main():
    p=argparse.ArgumentParser()
    for k in ('inventory','paths','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    if a.output.exists():raise ValueError('immutable_output_exists')
    hashes={k:hashlib.sha256(getattr(a,k).read_bytes()).hexdigest() for k in ('inventory','paths')}
    if hashes!={'inventory':'de2fa0984869c7dbdcf1b13c24e400248100af6f5cf62c7363bf81cb239c406c','paths':'86a8d873a849c6da7ee1562bb345b1c3a488b34217f84518cfe9885266150379'}:raise ValueError('pinned_original_inputs')
    result=dict(schema='SuccessorSelectedGeometryProfileV1',source_hashes=hashes,runtime_authority='NONE',
                interpretation='EXPLORATORY_DESCRIPTION_NOT_CAUSAL_PROOF_OR_NEW_GATE',
                groups=profile(json.loads(a.inventory.read_bytes()),json.loads(a.paths.read_bytes())))
    with a.output.open('x',encoding='utf-8',newline='\n') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps([dict(layer=g['layer'],side=g['side'],state=g['state'],cells=len(g['cells']),means=g['means']) for g in result['groups']]))

if __name__=='__main__':main()
