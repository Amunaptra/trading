"""Streaming read-only chain verification through one frozen durable head."""
from datetime import date,timedelta
import hashlib,json
from pathlib import Path

MAX_ROW=1000000
MAX_BYTES=4*1024**3


def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def digest(x):return hashlib.sha256(x).hexdigest()


def scan(root,start_day,visit,*,captured=None,max_days=2,max_bytes=MAX_BYTES):
    root=Path(root);raw=(root/'durable_head.json').read_bytes() if captured is None else canonical(captured)
    if len(raw)>4096:raise ValueError('head_bound')
    envelope=json.loads(raw);head=envelope['head']
    if digest(canonical(head))!=envelope['head_sha256']:raise ValueError('head_checksum')
    first=date.fromisoformat(start_day);last=date.fromisoformat(head['day'])
    if type(max_days) is not int or not 0<=max_days<=7:raise ValueError('cold_day_bound_invalid')
    if type(max_bytes) is not int or not 0<max_bytes<=7*1024**3:raise ValueError('cold_byte_bound_invalid')
    if not 0<=(last-first).days<=max_days or not 1<=head['segment']<=64:raise ValueError('cold_day_or_segment_bound')
    previous=None;anchor=None;segments=[];total=rows=0;day=first
    while day<=last:
        directory=root/('date='+day.isoformat())
        paths=sorted(directory.glob('segment=*.jsonl'))
        if day==last:paths=[directory/('segment=%06d.jsonl'%i) for i in range(1,head['segment']+1)]
        if not paths or len(paths)>64:raise ValueError('partition_missing_or_bound')
        numbers=[int(p.stem.split('=')[1]) for p in paths]
        if numbers!=list(range(1,len(paths)+1)):raise ValueError('partition_segment_gap')
        for p in paths:
            limit=head['segment_bytes'] if day==last and p==paths[-1] else p.stat().st_size
            if not 0<limit<=67108864 or total+limit>max_bytes:raise ValueError('cold_byte_bound')
            sha=hashlib.sha256();read=0
            with p.open('rb') as stream:
                while read<limit:
                    line=stream.readline(min(MAX_ROW+1,limit-read))
                    if not line.endswith(b'\n') or len(line)>MAX_ROW:raise ValueError('committed_torn_row')
                    read+=len(line);sha.update(line);row=json.loads(line);claimed=row.pop('record_sha256')
                    if digest(canonical(row))!=claimed:raise ValueError('record_checksum')
                    if previous is not None and row['previous_record_sha256']!=previous:raise ValueError('record_chain_gap')
                    if previous is None:anchor=row['previous_record_sha256']
                    previous=claimed;rows+=1;visit(row)
            total+=read;segments.append(dict(path=p.relative_to(root).as_posix(),committed_bytes=limit,sha256=sha.hexdigest()))
        day+=timedelta(days=1)
    if previous!=head['previous_record_sha256']:raise ValueError('terminal_head_mismatch')
    if sum(p['committed_bytes'] for p in segments if p['path'].startswith('date='+head['day']+'/'))!=head['daily_bytes']:
        raise ValueError('terminal_daily_bytes_mismatch')
    return dict(captured_head=envelope,segments=segments,scanned_bytes=total,scanned_rows=rows,
        first_partition_predecessor=anchor,genesis_verified=False,terminal_head_verified=True)
