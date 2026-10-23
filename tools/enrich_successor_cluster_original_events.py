"""Seven exact byte-pointer reads; no historical rescan or financial mutation."""
import argparse
import hashlib
import json
from pathlib import Path


def canonical(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()


def main():
    p=argparse.ArgumentParser();p.add_argument('--parent',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();stage=Path('/tmp/successor_impulse_origin_20261010')
    if a.output.resolve().parent!=stage or a.output.exists():raise ValueError('cold_immutable_output')
    raw=a.parent.read_bytes();parent=json.loads(raw)
    if parent['expected']!=7 or parent['matched']!=7 or parent['missing']:raise ValueError('all_seven_scope')
    lake=Path('/mnt/SlotEng/Project/trading/data_lake/cpc_successor/entry_v2_coverage').resolve()
    for row in parent['sources']:
        pointer=row['pointer'];path=Path(pointer['path']).resolve()
        if not path.is_relative_to(lake) or not 0<pointer['bytes']<=1000000 or pointer['offset']<0:
            raise ValueError('source_pointer_bound')
        with path.open('rb') as f:f.seek(pointer['offset']);line=f.read(pointer['bytes'])
        if not line.endswith(b'\n'):raise ValueError('torn_pointer_read')
        event=json.loads(line);claimed=event.pop('record_sha256')
        if claimed!=pointer['record_sha256'] or hashlib.sha256(canonical(event)).hexdigest()!=claimed:
            raise ValueError('original_source_record_changed')
        if event['results']['short']!=row['original_native_result'] or event['aggressor_flow_evidence']!=row['original_input_archive']:
            raise ValueError('source_parent_changed')
        row['original_pattern_event']=event
    parent['parent_capture_sha256']=hashlib.sha256(raw).hexdigest()
    parent['enrichment_reads']=7
    parent['enrichment_bytes']=sum(r['pointer']['bytes'] for r in parent['sources'])
    parent['whole_original_events_retained']=True
    with a.output.open('x',encoding='utf-8') as f:json.dump(parent,f,sort_keys=True,indent=2)
    print(json.dumps(dict(enrichment_reads=7,enrichment_bytes=parent['enrichment_bytes'],
        pattern_keys=list(parent['sources'][0]['original_pattern_event']))))


if __name__=='__main__':main()
