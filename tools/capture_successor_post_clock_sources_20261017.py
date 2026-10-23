"""Original decision evidence for all eight frozen owners, not selected stops."""
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_post_clock_sources_20261017')
sys.path.insert(0, str(ROOT))
import tools
tools.__path__ = [str(Path('/tmp/successor_impulse_origin_20261010/tools')), *tools.__path__]
from tools.capture_successor_short_cluster_sources import record, endpoints, canonical, sha, MAX_ROW
from tools.capture_successor_joint_sources import positive_locator_ranges
from research_lab.cpc_successor_v1.aggressor_flow_observations_v2 import replay_work_archive


def adaptive_positive_range(header, clock):
    """Seek hints only: unordered clocks can miss; no absence inference."""
    low, high = 0, header['committed_bytes']
    probes = []
    with Path(header['path']).open('rb') as stream:
        for _ in range(12):
            if high - low <= 2 * 1024**2: break
            middle = (low + high) // 2
            stream.seek(middle); stream.readline(MAX_ROW + 1)
            offset = stream.tell()
            line = stream.readline(min(MAX_ROW + 1, header['committed_bytes'] - offset))
            if not line: break
            event, claimed = record(line)
            at = event['recorded_at_ms']
            probes.append(dict(offset=offset, bytes=len(line), recorded_at_ms=at, record_sha256=claimed))
            if at < clock: low = offset
            else: high = middle
    # A close produces a batch of many symbols AFTER the first receipt at that
    # clock. The larger trailing read covers that batch; it is only an I/O
    # locator bound, never a market/admission parameter or absence proof.
    return (max(0, low - 2 * 1024**2), min(header['committed_bytes'], high + 8 * 1024**2)), probes


def main(*,capture_path=ROOT/'data_lake/research/successor_post_clock_epoch_20261017_v1/capture_v1.json',
         input_pin='0fae1969808df0c6528e84355f402bf2d646fe3a539cd55611f5f81892f92de3',expected_count=8,stage=STAGE):
    os.nice(15)
    output = stage / 'original_sources_v1.json'
    if output.exists(): raise ValueError('immutable_output_required')
    raw = capture_path.read_bytes()
    if sha(raw) != input_pin:
        raise ValueError('frozen_epoch_pin')
    capture = json.loads(raw)
    if type(expected_count)is not int or expected_count<=0 or len(capture['owners']) != expected_count: raise ValueError('explicit_whole_owner_population')
    lake = ROOT / 'data_lake/cpc_successor/entry_v2_coverage'
    head_raw = (lake / 'durable_head.json').read_bytes()
    if len(head_raw) > 4096: raise ValueError('head_bound')
    envelope = json.loads(head_raw); head = envelope['head']
    if sha(canonical(head)) != envelope['head_sha256']: raise ValueError('head_checksum')
    plans = [item['owner']['signal_plan'] for item in capture['owners']]
    day = datetime.fromtimestamp(plans[0]['close_time'] / 1000, timezone.utc).date().isoformat()
    if any(datetime.fromtimestamp(p['close_time'] / 1000, timezone.utc).date().isoformat() != day for p in plans):
        raise ValueError('one_frozen_day')
    paths = sorted((lake / ('date=' + day)).glob('segment=*.jsonl'))
    if not 0 < len(paths) <= 128: raise ValueError('day_segment_bound')
    headers = []
    for path in paths:
        n = int(path.stem.split('=')[1])
        if day == head['day'] and n > head['segment']: continue
        limit = head['segment_bytes'] if day == head['day'] and n == head['segment'] else path.stat().st_size
        headers.append(endpoints(path, limit))
    retained = []; spans = []; total = 0
    for item, plan in zip(capture['owners'], plans):
        checkpoint = stage / ('source_' + plan['candidate_id'] + '.json')
        if checkpoint.exists():
            cached = json.loads(checkpoint.read_text())
            pointer = cached['source']['pointer']
            with Path(pointer['path']).open('rb') as stream:
                stream.seek(pointer['offset']); event, claimed = record(stream.read(pointer['bytes']))
            if (claimed != pointer['record_sha256'] or event != cached['source']['event']
                or event['symbol'] != plan['symbol'] or event['close_time'] != plan['close_time']
                or event['aggressor_flow_evidence']['price_evidence_id'] != plan['source_evidence_id']
                or cached['canonical'] != item['canonical']): raise ValueError('checkpoint_identity')
            retained.append(cached)
            continue
        t = plan['close_time']; wanted = plan['source_evidence_id'].encode()
        choices = [i for i, h in enumerate(headers)
                   if min(h['first_recorded_ms'], h['last_recorded_ms']) <= t + 300000
                   and max(h['first_recorded_ms'], h['last_recorded_ms']) >= t]
        selected = [headers[j] for j in sorted({j for i in choices for j in (i-1, i, i+1) if 0 <= j < len(headers)})]
        matches = []; scanned = 0
        for header in selected:
            interval, probes = adaptive_positive_range(header, t)
            for start, end in [interval]:
                digest = hashlib.sha256()
                with Path(header['path']).open('rb') as stream:
                    stream.seek(start)
                    if start: stream.readline(MAX_ROW + 1)
                    begin = stream.tell()
                    while stream.tell() < end:
                        offset = stream.tell()
                        line = stream.readline(min(MAX_ROW + 1, header['committed_bytes'] - offset))
                        if not line: break
                        scanned += len(line); total += len(line); digest.update(line)
                        if scanned > 32 * 1024**2 or total > 256 * 1024**2: raise ValueError('positive_read_budget')
                        if not line.endswith(b'\n') or len(line) > MAX_ROW: raise ValueError('complete_row_required')
                        if b'"kind":"PATTERN_EVALUATION"' not in line or wanted not in line: continue
                        event, claimed = record(line)
                        if (event.get('symbol') != plan['symbol'] or event.get('close_time') != t
                            or event['aggressor_flow_evidence']['price_evidence_id'] != plan['source_evidence_id']): continue
                        native = event['results'][plan['side']]
                        if any(event[k] != plan[k] for k in ('membership_sha256', 'entry_policy_sha256')):
                            raise ValueError('source_version')
                        if native['signal_close_time'] != t: raise ValueError('source_close_identity')
                        if any(Decimal(str(native[k])) != Decimal(plan[k]) for k in ('stop_price', 'target_price')):
                            raise ValueError('source_geometry_identity')
                        flow = replay_work_archive(event['aggressor_flow_evidence'])
                        if not flow['as_of_ms'] <= event['recorded_at_ms'] <= item['owner']['submitted_at_ms']:
                            raise ValueError('source_before_order_clock')
                        matches.append(dict(event=event, pointer=dict(path=header['path'], offset=offset,
                                             bytes=len(line), record_sha256=claimed)))
                    spans.append(dict(candidate=plan['candidate_id'], path=header['path'], start=begin,
                                      end=stream.tell(), sha256=digest.hexdigest(), positive_seek_probes=probes))
        if len(matches) != 1: raise ValueError('positive_source_not_unique:' + plan['candidate_id'] + ':' + str(len(matches)))
        selected_source = dict(candidate=plan['candidate_id'], canonical=item['canonical'], source=matches[0])
        with checkpoint.open('x') as stream: json.dump(selected_source, stream, sort_keys=True, indent=2)
        retained.append(selected_source)
        print(json.dumps(dict(symbol=plan['symbol'], outcome=item['canonical']['outcome'], positive_match=1, scanned=scanned)), flush=True)
    result = dict(input_sha256=sha(raw), owners=retained, captured_head=envelope, spans=spans,
                  total_scanned_bytes=total, full_chain_verified=False, absence_inferred=False,
                  exchange_requests=0, runtime_changes=0, financial_writes=0)
    with output.open('x') as stream: json.dump(result, stream, sort_keys=True, indent=2)
    print(json.dumps(dict(matched=len(retained), output=str(output), bytes=output.stat().st_size, total_scanned_bytes=total)))


if __name__ == '__main__': main()
