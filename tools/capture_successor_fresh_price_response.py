"""Rehash already-certified forward spans; preserve compact original archives."""
import base64
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0,str(ROOT))
import tools
tools.__path__=[str(STAGE/'tools'),*tools.__path__]
from tools.analyze_successor_fresh_price_response import measure
from research_lab.cpc_successor_v1.aggressor_flow_observations_v2 import replay_work_archive


def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()


def main():
    source_path=STAGE/'successor_fresh_flow_closures_20261013_v1.json';raw=source_path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!='f8b916dffd2a5780b072404072c2be4aba076d39a7bb1e4bbc3d43fdbe8c6c71':raise ValueError('source_pin')
    source=json.loads(raw)
    if not source['previous_anchor_and_new_head_verified'] or source['matched']!=10:raise ValueError('certified_forward_source')
    targets={(r['symbol'],r['original_source_close'],r['source_evidence_id']):r for r in source['rows']}
    regex=re.compile(b'|'.join(re.escape(b'"symbol":'+json.dumps(s).encode()) for s in sorted({r['symbol'] for r in source['rows']})))
    rows={};spans=[];total=decoded=0;lake=(ROOT/'data_lake/cpc_successor/entry_v2_coverage').resolve()
    for span in source['spans']:
        path=Path(span['path']).resolve();start,end=span['start'],span['end']
        if not path.is_relative_to(lake) or not 0<=start<=end<=67108864 or total+end-start>384*1024**2:
            raise ValueError('certified_span_bound')
        digest=hashlib.sha256();at=start
        with path.open('rb') as stream:
            stream.seek(start)
            while at<end:
                line=stream.readline(min(1000001,end-at));at+=len(line);digest.update(line)
                if not line.endswith(b'\n') or len(line)>1000000:raise ValueError('bounded_complete_row')
                if not regex.search(line):continue
                event=json.loads(line);record=event.pop('record_sha256');decoded+=1
                if hashlib.sha256(canonical(event)).hexdigest()!=record:raise ValueError('selected_row_hash')
                if event['kind']!='PATTERN_EVALUATION':continue
                archive=event.get('aggressor_flow_evidence')
                if not isinstance(archive,dict) or 'price_evidence_id' not in archive:continue
                key=(event['symbol'],event['close_time'],archive['price_evidence_id'])
                if key not in targets:continue
                if key in rows:raise ValueError('duplicate_original_source')
                original=targets[key]
                if record!=original['record_sha256']:raise ValueError('original_record_identity')
                flow=replay_work_archive(archive)
                body_raw=gzip.decompress(base64.b64decode(archive['gzip_base64'],validate=True))
                if len(body_raw)>262144 or hashlib.sha256(body_raw).hexdigest()!=archive['raw_sha256']:raise ValueError('archive_identity')
                body=json.loads(body_raw);prices=body['work']['source']['bars'];lookup={r['close_time']:r for r in prices}
                measures=[]
                for bar in flow['bars'][-3:]:
                    previous=lookup[bar['close_time']-300000]['close']
                    measures.append(measure(lookup[bar['close_time']],previous,bar,original['side']))
                rows[key]=dict(actual=original,original_input_archive=archive,price_response=measures,
                    original_native_result=event['results'][original['side']],new_economic_validation=False)
        if digest.hexdigest()!=span['sha256']:raise ValueError('certified_span_changed')
        total+=end-start;spans.append(span)
    if set(rows)!=set(targets):raise ValueError('all_ten_required')
    result=dict(source_sha256=hashlib.sha256(raw).hexdigest(),rows=sorted(rows.values(),key=lambda r:r['actual']['opened_at']),
        rehashed_bytes=total,selected_decoded_rows=decoded,spans=spans,previous_chain_proof_reused=True,
        new_head_or_genesis_verified=False,request_count=0,financial_writes=0,economic_validation=False)
    path=STAGE/'successor_fresh_price_response_20261013_v1.json'
    with path.open('x',encoding='utf-8') as out:json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','spans')}))
    print(json.dumps([dict(symbol=r['actual']['symbol'],side=r['actual']['side'],outcome=r['actual']['outcome'],
        last=r['price_response'][-1]) for r in result['rows']]))


if __name__=='__main__':main()
