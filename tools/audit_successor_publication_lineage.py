"""Cold publication metadata, reusing a pinned fully verified archive proof.

This is NOT a fresh full record-chain verification or a consumer journal.
"""
import argparse, hashlib, json, re
from collections import Counter
from pathlib import Path

INV = 'de2fa0984869c7dbdcf1b13c24e400248100af6f5cf62c7363bf81cb239c406c'
OWNER = '4e09fbf05e604f4e65e90ff2c56c4582288c510ca12f4ff9252e3f986e429bf5'
KINDS = re.compile(rb'"kind":"SIGNAL_PLAN_[A-Z_]+"')

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=False, allow_nan=False).encode()

def extract(root, proof):
    if proof.get('terminal_head_verified') is not True:
        raise ValueError('prior_chain_proof_required')
    segments = proof['segments']
    if not 1 <= len(segments) <= 448:
        raise ValueError('segment_bound')
    if sum(s['committed_bytes'] for s in segments) > 5 * 1024**3:
        raise ValueError('total_byte_bound')
    events, total, rows, retained_bytes = [], 0, 0, 0
    paths = set()
    for segment in segments:
        name = segment['path']
        if not re.fullmatch(r'date=\d{4}-\d{2}-\d{2}/segment=\d{6}\.jsonl', name) or name in paths:
            raise ValueError('segment_identity')
        paths.add(name)
        limit = segment['committed_bytes']
        if type(limit) is not int or not 0 < limit <= 67108864:
            raise ValueError('segment_byte_bound')
        hashed, read = hashlib.sha256(), 0
        with (root / name).open('rb') as stream:
            while read < limit:
                raw = stream.readline(min(1000001, limit-read))
                if not raw.endswith(b'\n') or len(raw) > 1000000:
                    raise ValueError('committed_torn_or_oversized_row')
                offset = read
                read += len(raw)
                rows += 1
                hashed.update(raw)
                if not KINDS.search(raw):
                    continue
                row = json.loads(raw)
                claimed = row.pop('record_sha256')
                if hashlib.sha256(canonical(row)).hexdigest() != claimed:
                    raise ValueError('selected_record_checksum')
                if not row['kind'].startswith('SIGNAL_PLAN_'):
                    continue
                retained_bytes += len(raw)
                if len(events) >= 100000 or retained_bytes > 64*1024**2:
                    raise ValueError('metadata_retention_bound')
                events.append(dict(segment=name, offset=offset, record_sha256=claimed, event=row))
        if hashed.hexdigest() != segment['sha256']:
            raise ValueError('pinned_segment_checksum')
        total += read
    if total != proof['scanned_bytes'] or rows != proof['scanned_rows']:
        raise ValueError('prior_scan_count_mismatch')
    return dict(verification='PINNED_BYTES_REHASHED_REUSING_PRIOR_CHAIN_VERIFICATION',
                fresh_full_chain_verification=False, proof=proof, events=events,
                scanned_bytes=total, scanned_rows=rows)

def analyze(controls, owners, metadata):
    owner_map = {r['candidate']:r['ownership'] for r in owners['rows']}
    if len(owner_map) != len(owners['rows']):
        raise ValueError('duplicate_owner')
    rows=[]
    for c in controls:
        cid=c['candidate_id']
        joins={m['join']['evidence_id'] for m in c['market_results']
               if m.get('join') and m['join']['status']=='ENTRY_MARKET_WINDOW_OBSERVED'}
        evidence=[]
        for item in metadata['events']:
            e=item['event'];kind=e['kind']
            matched = (cid in e.get('plan_ids',[]) if kind=='SIGNAL_PLAN_PUBLICATION'
                       else cid in e.get('candidate_ids',[]) if kind=='SIGNAL_PLAN_PUBLICATION_FAILED'
                       else e.get('join_evidence_id') in joins if kind=='SIGNAL_PLAN_DRAFT_REJECTED'
                       else False)
            if not matched:
                continue
            if any(e.get(k)!=v for k,v in c['versions'].items()):
                raise ValueError('publication_source_version_mismatch')
            if e['recorded_at_ms'] <= c['close_time']:
                raise ValueError('publication_source_clock_mismatch')
            if kind=='SIGNAL_PLAN_PUBLICATION':
                at=e['published_at_ms']
                if not c['close_time'] < at < c['close_time']+15000 or at>e['recorded_at_ms']:
                    raise ValueError('published_candidate_clock_mismatch')
            evidence.append(item)
        facts=owner_map[cid]
        kinds={i['event']['kind'] for i in evidence}
        publication=('PRESENT_IN_PUBLISHED_SNAPSHOT' if 'SIGNAL_PLAN_PUBLICATION' in kinds
                     else 'DRAFT_REJECTION_RECORDED' if 'SIGNAL_PLAN_DRAFT_REJECTED' in kinds
                     else 'PUBLICATION_FAILURE_RECORDED' if 'SIGNAL_PLAN_PUBLICATION_FAILED' in kinds
                     else 'NO_CANDIDATE_SPECIFIC_PUBLICATION_EVIDENCE')
        rows.append(dict(candidate=cid,symbol=c['symbol'],side=c['side'],
                         public_pass=bool(joins),owner_quality=facts['quality'],
                         owner_state=facts.get('state'),publication=publication,evidence=evidence,
                         consumer_pre_reservation_reason='UNKNOWN_NOT_HISTORICALLY_JOURNALED'))
    groups=Counter((r['public_pass'],r['owner_quality'],r['publication']) for r in rows)
    return dict(rows=rows,groups=[dict(public_pass=k[0],owner_quality=k[1],publication=k[2],count=v)
                                for k,v in sorted(groups.items())],
                aggregate_expired_before_write=sum(i['event'].get('expired_before_write',0)
                    for i in metadata['events'] if i['event']['kind']=='SIGNAL_PLAN_PUBLICATION'),
                expiry_count_role='AGGREGATE_ONLY_NOT_ASSIGNABLE_TO_CANDIDATE')

def write(path, value):
    with path.open('x',encoding='utf-8',newline='\n') as stream:
        json.dump(value,stream,sort_keys=True,indent=2)

def main():
    p=argparse.ArgumentParser()
    for k in ('inventory','owners','metadata','contract','output'):
        p.add_argument('--'+k,type=Path,required=True)
    p.add_argument('--archive-root',type=Path)
    a=p.parse_args()
    if a.output.exists() or (a.archive_root and a.metadata.exists()):
        raise ValueError('immutable_output_exists')
    for path,sha in ((a.inventory,INV),(a.owners,OWNER)):
        if hashlib.sha256(path.read_bytes()).hexdigest()!=sha:
            raise ValueError('pinned_parent_checksum')
    inv=json.loads(a.inventory.read_bytes());owners=json.loads(a.owners.read_bytes())
    if a.archive_root:
        metadata=extract(a.archive_root,inv['proof'])
        metadata['inventory_sha256']=INV
        write(a.metadata,metadata)
    else:
        metadata=json.loads(a.metadata.read_bytes())
    if metadata['inventory_sha256']!=INV or metadata['proof']!=inv['proof']:
        raise ValueError('metadata_parent_mismatch')
    controls=[c for c in inv['patterns'] if c['result'].get('pattern_observed') is True
              and c['result']['status']=='ENTRY_WINDOW_OBSERVED']
    if len(controls)!=394 or len({c['candidate_id'] for c in controls})!=394:
        raise ValueError('original394_required')
    result=dict(schema='SuccessorPublicationLineageV1',runtime_authority='NONE',economic_cure='OPEN',
                parents=dict(inventory=INV,owners=OWNER),
                metadata_sha256=hashlib.sha256(a.metadata.read_bytes()).hexdigest(),
                contract_sha256=hashlib.sha256(a.contract.read_bytes()).hexdigest(),
                **analyze(controls,owners,metadata))
    write(a.output,result)
    print(json.dumps(dict(terminal=True,metadata_events=len(metadata['events']),groups=result['groups'])),flush=True)

if __name__=='__main__':main()
