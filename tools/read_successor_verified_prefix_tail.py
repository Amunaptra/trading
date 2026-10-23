"""Cold selected decode of pinned bytes, full verification of their appended tail.

Old full-chain proof is REUSED, not repeated. Callbacks must only accumulate
in-memory evidence; output is permitted only after this reader returns.
"""
import hashlib,json,re
from datetime import date,timedelta
from pathlib import Path
from tools.read_successor_committed_window import canonical,digest

def scan(root,prior,start_day,visit,symbols,*,max_bytes=5*1024**3,max_rollover_days=2):
    root=Path(root)
    if prior.get('terminal_head_verified') is not True:raise ValueError('prior_chain_proof_required')
    old=prior['captured_head']['head']
    if digest(canonical(old))!=prior['captured_head']['head_sha256']:raise ValueError('prior_head_checksum')
    with (root/'durable_head.json').open('rb') as f:raw=f.read(4097)
    if len(raw)>4096:raise ValueError('head_bound')
    captured=json.loads(raw);head=captured['head']
    if digest(canonical(head))!=captured['head_sha256']:raise ValueError('head_checksum')
    first,last=date.fromisoformat(old['day']),date.fromisoformat(head['day'])
    if (type(max_rollover_days) is not int or not 0<=max_rollover_days<=2
            or not 0<=(last-first).days<=max_rollover_days
            or date.fromisoformat(start_day)>first or not 1<=head['segment']<=64
            or (first==last and head['segment']<old['segment'])):
        raise ValueError('monotonic_bounded_tail_required')
    if type(max_bytes) is not int or not 0<max_bytes<=5*1024**3:raise ValueError('resource_bound')
    if not isinstance(symbols,set) or not 1<=len(symbols)<=512:raise ValueError('symbol_bound')
    needles=[b'"symbol":'+json.dumps(s,ensure_ascii=False,separators=(',',':')).encode() for s in sorted(symbols)]
    selected=re.compile(b'|'.join(re.escape(n) for n in needles))
    total=old_rows=selected_rows=tail_rows=0;verified=[]
    previous=old['previous_record_sha256']
    for s in prior['segments']:
        if s['path']<'date='+start_day+'/':continue
        if not re.fullmatch(r'date=\d{4}-\d{2}-\d{2}/segment=\d{6}\.jsonl',s['path']):raise ValueError('segment_path')
        limit=s['committed_bytes'];hashed=hashlib.sha256();read=0
        if not 0<limit<=67108864 or total+limit>max_bytes:raise ValueError('cold_byte_bound')
        with (root/s['path']).open('rb') as f:
            while read<limit:
                line=f.readline(min(1000001,limit-read))
                if not line.endswith(b'\n') or len(line)>1000000:raise ValueError('committed_row_bound')
                read+=len(line);hashed.update(line);old_rows+=1
                if selected.search(line):
                    row=json.loads(line);claimed=row.pop('record_sha256')
                    if digest(canonical(row))!=claimed:raise ValueError('selected_record_checksum')
                    visit(row);selected_rows+=1
        if hashed.hexdigest()!=s['sha256']:raise ValueError('pinned_prefix_checksum')
        total+=read;verified.append(s)
    # The frozen terminal prefix must have been rehashed before seeking past it.
    terminal='date='+old['day']+'/segment=%06d.jsonl'%old['segment']
    if not any(s['path']==terminal and s['committed_bytes']==old['segment_bytes'] for s in verified):
        raise ValueError('terminal_prefix_not_verified')
    tail=[]
    day=first;planned=[]
    while day<=last:
        directory=root/('date='+day.isoformat())
        if day==last:
            numbers=list(range(1,head['segment']+1))
        else:
            paths=sorted(directory.glob('segment=*.jsonl'))
            numbers=[int(p.stem.split('=')[1]) for p in paths]
            if not numbers or len(numbers)>64 or numbers!=list(range(1,len(numbers)+1)):
                raise ValueError('rollover_partition_gap')
        beginning=old['segment'] if day==first else 1
        if numbers[-1]<beginning:raise ValueError('rollover_terminal_missing')
        for number in numbers[beginning-1:]:
            path=directory/('segment=%06d.jsonl'%number)
            start=old['segment_bytes'] if day==first and number==old['segment'] else 0
            limit=head['segment_bytes'] if day==last and number==head['segment'] else path.stat().st_size
            planned.append((path,start,limit))
        day+=timedelta(days=1)
    for path,start,limit in planned:
        if not start<=limit<=67108864 or total+limit-start>max_bytes:raise ValueError('tail_byte_bound')
        hashed=hashlib.sha256();read=start
        with path.open('rb') as f:
            f.seek(start)
            while read<limit:
                line=f.readline(min(1000001,limit-read))
                if not line.endswith(b'\n') or len(line)>1000000:raise ValueError('tail_row_bound')
                read+=len(line);hashed.update(line);row=json.loads(line);claimed=row.pop('record_sha256')
                if digest(canonical(row))!=claimed or row['previous_record_sha256']!=previous:
                    raise ValueError('tail_record_chain')
                previous=claimed;tail_rows+=1
                if selected.search(line):visit(row);selected_rows+=1
        total+=limit-start
        tail.append(dict(path=path.relative_to(root).as_posix(),start=start,end=limit,sha256=hashed.hexdigest()))
    if previous!=head['previous_record_sha256']:raise ValueError('terminal_head_mismatch')
    if old['rows']+tail_rows!=head['rows']:raise ValueError('tail_row_count_mismatch')
    current_bytes=sum(s['end']-s['start'] for s in tail if s['path'].startswith('date='+head['day']+'/'))
    if (old['daily_bytes'] if first==last else 0)+current_bytes!=head['daily_bytes']:
        raise ValueError('tail_daily_bytes_mismatch')
    return dict(verification='PINNED_SELECTED_PREFIX_BYTES_AND_FULL_APPENDED_CHAIN',
                reused_full_chain_proof=True,fresh_full_old_chain_verification=False,
                prior_head=prior['captured_head'],captured_head=captured,
                verified_prefix_segments=verified,verified_tail_segments=tail,
                scanned_bytes=total,old_rows=old_rows,tail_rows=tail_rows,
                selected_decoded_rows=selected_rows,terminal_head_verified=True,genesis_verified=False)
