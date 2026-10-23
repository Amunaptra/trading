"""Repair count metadata from complete sealed conflicts; no raw data rewrite/rescan."""
from collections import Counter
import hashlib
import json
from pathlib import Path


def main():
    stage=Path('/tmp/successor_impulse_origin_20261010')
    raw=(stage/'successor_minute_alignment_20261012_v2.json').read_bytes()
    pin=hashlib.sha256(raw).hexdigest()
    if pin!='dbce0a8f0adc3b6755e6436d2b563a667e65b067976e25f85b5228d3d5a1560c':raise ValueError('sealed_input')
    r=json.loads(raw)
    for row in r['files']:
        if row['conflict_details_capped'] or len(row['conflict_details'])!=row['conflict_groups']:
            raise ValueError('cannot_reconstruct_full_counts')
        row['changed_fields']=dict(Counter(k for x in row['conflict_details'] for k in x['changes']))
    r.update(original_v2_sha256=pin,normalizer_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        fixed_verifier_sha256=hashlib.sha256((stage/'tools/verify_successor_minute_archives.py').read_bytes()).hexdigest(),
        raw_archives_reverified=False,correction='CHANGED_FIELD_COUNTS_ONLY_FROM_ALL_SEALED_DETAILS')
    with (stage/'successor_minute_alignment_20261012_v3.json').open('x',encoding='utf-8') as out:json.dump(r,out,sort_keys=True,indent=2)
    print(json.dumps(dict(months=r['month_count'],minute_rows=r['minute_rows'],conflict_groups=r['total_conflict_groups'],
        differing_fields=dict(sum((Counter(x['changed_fields']) for x in r['files']),Counter())))))


if __name__=='__main__':main()
