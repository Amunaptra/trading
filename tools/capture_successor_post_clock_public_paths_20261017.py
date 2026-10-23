"""Existing PUBLIC archived price path through each frozen owner's close."""
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import os

STAGE = Path('/tmp/successor_post_clock_sources_20261017')
ROOT = Path('/mnt/SlotEng/Project/trading')
spec = importlib.util.spec_from_file_location('source_locator', STAGE/'capture_successor_post_clock_sources_20261017.py')
locator = importlib.util.module_from_spec(spec); spec.loader.exec_module(locator)


def main(*,capture_path=ROOT/'data_lake/research/successor_post_clock_epoch_20261017_v1/capture_v1.json',
         input_pin='0fae1969808df0c6528e84355f402bf2d646fe3a539cd55611f5f81892f92de3',stage=STAGE,
         archive_day='2026-10-17'):
    os.nice(15)
    output = stage / 'public_paths_v1.json'
    if output.exists(): raise ValueError('immutable_output_required')
    raw = capture_path.read_bytes()
    if locator.sha(raw) != input_pin: raise ValueError('epoch_pin')
    epoch = json.loads(raw)
    lake = ROOT/'data_lake/cpc_successor/entry_v2_coverage'
    envelope = json.loads((lake/'durable_head.json').read_bytes()); head = envelope['head']
    if locator.sha(locator.canonical(head)) != envelope['head_sha256']: raise ValueError('head_checksum')
    day = datetime.strptime(archive_day,'%Y-%m-%d').date().isoformat()
    paths = sorted((lake/('date='+day)).glob('segment=*.jsonl'))
    if not 0 < len(paths) <= 128: raise ValueError('day_segment_bound')
    headers = []
    for path in paths:
        n = int(path.stem.split('=')[1])
        if day == head['day'] and n > head['segment']: continue
        limit = head['segment_bytes'] if day == head['day'] and n == head['segment'] else path.stat().st_size
        headers.append(locator.endpoints(path, limit))
    retained = []; spans = []; scanned = 0
    for item in epoch['owners']:
        plan = item['owner']['signal_plan']; cid = item['candidate']
        exit_time = max(o['time'] for o in item['owner'].get('exit_orders', [item['owner']['exit_order']]))
        close = ((exit_time+1+299999)//300000)*300000-1
        if datetime.fromtimestamp(close/1000,timezone.utc).date().isoformat() != day: raise ValueError('path_day')
        entry_time = item['owner']['entry_order']['time']
        first_close = (entry_time//300000+1)*300000-1
        if first_close <= entry_time: first_close += 300000
        if first_close > exit_time:
            # No closed 5m observation exists inside this holding interval.
            # Do not spend archive I/O to label missing resolution as failure
            # or success, and never inspect the future straddling candle.
            retained.append(dict(candidate=cid,exit_time_ms=exit_time,
                                 observation_state='NO_PRE_EXIT_CLOSED_5M',source=None))
            print(json.dumps(dict(symbol=plan['symbol'],observation_state='NO_PRE_EXIT_CLOSED_5M')),flush=True)
            continue
        checkpoint = stage / ('public_path_'+cid+'.json')
        if checkpoint.exists():
            cached = json.loads(checkpoint.read_text()); ptr = cached['source']['pointer']
            with Path(ptr['path']).open('rb') as stream:
                stream.seek(ptr['offset']); event, claimed = locator.record(stream.read(ptr['bytes']))
            if (event != cached['source']['event'] or claimed != ptr['record_sha256']
                or event['symbol'] != plan['symbol'] or event['close_time'] != close): raise ValueError('checkpoint_drift')
            retained.append(cached); continue
        choices = [i for i,h in enumerate(headers) if min(h['first_recorded_ms'],h['last_recorded_ms']) <= close+300000
                   and max(h['first_recorded_ms'],h['last_recorded_ms']) >= close]
        selected = [headers[j] for j in sorted({j for i in choices for j in (i-1,i,i+1) if 0 <= j < len(headers)})]
        found = []; current_bytes = 0
        for header in selected:
            (start,end), probes = locator.adaptive_positive_range(header,close)
            with Path(header['path']).open('rb') as stream:
                stream.seek(start)
                if start: stream.readline(locator.MAX_ROW+1)
                begin = stream.tell()
                while stream.tell() < end:
                    offset = stream.tell(); line = stream.readline(min(locator.MAX_ROW+1,header['committed_bytes']-offset))
                    if not line: break
                    scanned += len(line); current_bytes += len(line)
                    if scanned > 256*1024**2 or current_bytes > 32*1024**2: raise ValueError('positive_byte_budget')
                    if not line.endswith(b'\n') or len(line)>locator.MAX_ROW: raise ValueError('complete_row')
                    if b'"kind":"PATTERN_EVALUATION"' not in line or ('"symbol":"'+plan['symbol']+'"').encode() not in line: continue
                    event, claimed = locator.record(line)
                    if event['symbol'] != plan['symbol'] or event['close_time'] != close: continue
                    locator.replay_work_archive(event['aggressor_flow_evidence'])
                    found.append(dict(event=event,pointer=dict(path=header['path'],offset=offset,bytes=len(line),record_sha256=claimed)))
                spans.append(dict(candidate=cid,path=header['path'],start=begin,end=stream.tell(),positive_seek_probes=probes))
        if len(found) != 1: raise ValueError('unique_positive_path_required:'+cid+':'+str(len(found)))
        row = dict(candidate=cid,exit_time_ms=exit_time,source=found[0])
        with checkpoint.open('x') as stream: json.dump(row,stream,sort_keys=True,indent=2)
        retained.append(row)
        print(json.dumps(dict(symbol=plan['symbol'],outcome=item['canonical']['outcome'],source_close=close,bytes=current_bytes)),flush=True)
    with output.open('x') as stream:
        json.dump(dict(owners=retained,input_sha256=locator.sha(raw),captured_head=envelope,spans=spans,
                       scanned_bytes=scanned,absence_inferred=False,exchange_requests=0,runtime_changes=0,financial_writes=0),stream,sort_keys=True,indent=2)
    print(json.dumps(dict(matched=len(retained),scanned_bytes=scanned,output=str(output))))


if __name__ == '__main__': main()
