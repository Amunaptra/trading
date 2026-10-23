"""All2286 saved receipt/price joins and summaries; no new raw source read."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from tools.audit_successor_positioning_availability import measure
from tools.analyze_successor_positioning_controls import summarize


def main():
    p=argparse.ArgumentParser()
    for k in ('result','source','output'):p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args();raw=a.result.read_bytes();source_raw=a.source.read_bytes()
    if len(raw)>64*1024**2 or hashlib.sha256(raw).hexdigest()!='44a610191795959e2ae37485be60f54b7562e1bc1a0f03fb3937ad636a5891ad':raise ValueError('result_pin_or_bound')
    if hashlib.sha256(source_raw).hexdigest()!='86a8d873a849c6da7ee1562bb345b1c3a488b34217f84518cfe9885266150379':raise ValueError('source_pin')
    r=json.loads(raw);source=json.loads(source_raw)
    controls={(c['candidate_id'],json.dumps(c['versions'],sort_keys=True)):c for c in source['rows']}
    if len(r['rows'])!=2286 or len(controls)!=2286:raise ValueError('full_population')
    seen=set()
    for row in r['rows']:
        key=(row['candidate'],json.dumps(row['versions'],sort_keys=True))
        if key in seen:raise ValueError('duplicate_join')
        seen.add(key);c=controls[key]
        if any(row[k]!=c[k] for k in ('symbol','side','close_time','structural','market')) or row['price_path']!=c['path']:raise ValueError('original_price_identity')
        oi=row['oi'];proxy=dict(candidate=c['candidate_id'],symbol=c['symbol'],side=c['side'],outcome='NOT_AN_EXECUTED_TRADE',
            pattern=dict(as_of_ms=c['original_geometry']['as_of_ms']),context=dict(receipt_cutoff_ms=None))
        if measure(proxy,oi['selected_receipts'])!=oi:raise ValueError('causal_oi_replay')
    rebuilt=summarize(r['rows'])
    differences=[]
    for key,value in rebuilt.items():
        if key!='within_cell_correlation':
            if value!=r[key]:raise ValueError('summary_replay:'+key)
            continue
        if len(value)!=len(r[key]):raise ValueError('correlation_scope')
        for local,remote in zip(value,r[key]):
            for field,v in local.items():
                saved=remote[field]
                if field=='within_cell_pearson' and v is not None and saved is not None:
                    if not math.isclose(v,saved,abs_tol=1e-12,rel_tol=1e-12):raise ValueError('correlation_numerical_mismatch')
                    if v!=saved:differences.append(dict(side=local['side'],local=v,remote=saved,absolute_difference=abs(v-saved)))
                elif v!=saved:raise ValueError('correlation_metadata')
    proof=dict(all_controls=2286,all_original_price_fields_identical=True,all_saved_oi_measurements_equal=True,
        all_groups_equal=True,correlations_equal_within_absolute_1e_12_relative_1e_12=True,
        correlation_float_differences=differences,result_sha256=hashlib.sha256(raw).hexdigest(),
        raw_oi_journal_independent_replay=False,economic_validation=False,runtime_authority='NONE')
    with a.output.open('x',encoding='utf-8') as out:json.dump(proof,out,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()
