"""Rehash already-chain-certified spans; no new head/chain or reindex claim."""
import hashlib
import json
from pathlib import Path
import re
from tools.read_successor_committed_window import canonical,digest


def scan(root,proof,symbols,visit):
    root=Path(root).resolve()
    if not proof.get('terminal_head_verified') or not proof.get('reused_full_chain_proof'):
        raise ValueError('certified_chain_required')
    if not isinstance(symbols,set) or not 1<=len(symbols)<=512:raise ValueError('symbol_bound')
    regex=re.compile(b'|'.join(re.escape(b'"symbol":'+json.dumps(s,separators=(',',':')).encode()) for s in sorted(symbols)))
    spans=[dict(path=s['path'],start=0,end=s['committed_bytes'],sha256=s['sha256']) for s in proof['verified_prefix_segments']]
    spans+=proof['verified_tail_segments'];total=selected=0;seen={}
    for s in spans:
        if not re.fullmatch(r'date=\d{4}-\d{2}-\d{2}/segment=\d{6}\.jsonl',s['path']):raise ValueError('span_path')
        path=(root/s['path']).resolve()
        if not path.is_relative_to(root):raise ValueError('span_outside_root')
        start,end=s['start'],s['end']
        if not 0<=start<end<=67108864 or total+end-start>2*1024**3:raise ValueError('span_bound')
        if start!=seen.get(s['path'],0):raise ValueError('span_gap_or_overlap')
        seen[s['path']]=end;h=hashlib.sha256();at=start
        with path.open('rb') as f:
            f.seek(start)
            while at<end:
                line=f.readline(min(1000001,end-at))
                if len(line)>1000000 or not line.endswith(b'\n'):raise ValueError('span_row_bound')
                at+=len(line);h.update(line)
                if regex.search(line):
                    row=json.loads(line);claimed=row.pop('record_sha256')
                    if digest(canonical(row))!=claimed:raise ValueError('selected_checksum')
                    visit(row);selected+=1
        if h.hexdigest()!=s['sha256']:raise ValueError('certified_span_changed')
        total+=end-start
    return dict(scanned_bytes=total,selected_decoded_rows=selected,spans=len(spans),
        role='REHASH_SEALED_SPANS_REUSE_PRIOR_CHAIN_NO_NEW_HEAD',new_chain_verification=False,
        captured_head=proof['captured_head'],exchange_requests=0,financial_writes=0)
