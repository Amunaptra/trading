"""Exact Q identity search in bounded existing journal tails; no exchange IO."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path('/mnt/SlotEng/Project/trading/execution_layer_v4')
NAMES = ('runtime/exchange_write_events.jsonl',
         'runtime/execution_quality_events.jsonl',
         'runtime/profit_lock_events.jsonl',
         'logs/successor_demo_consumer_v2.log')
TOKENS = (b'1000000245216163', b'1000000245216167', b'289434728',
          b'v4stop_QUSDT_e79d2f5be78f',
          b'e85575415538656c0e2a42c3d4ab219846449bc1dc9cba4aeb5ddfaf1a7568b5')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.parent != Path('/tmp/successor_q_stop_20261018'):
        raise ValueError('scratch_output_only')
    results = []
    for relative in NAMES:
        path = ROOT / relative
        with path.open('rb') as stream:
            stream.seek(0, 2)
            size = stream.tell()
            start = max(0, size-1024*1024)
            stream.seek(start)
            raw = stream.read(1024*1024)
        skip = raw.find(b'\n')+1 if start else 0
        matches = []
        offset = start+skip
        for line in raw[skip:].splitlines(keepends=True):
            if any(token in line for token in TOKENS):
                if len(line) > 262144 or len(matches) >= 128:
                    raise ValueError('matched_record_bound')
                matches.append(dict(offset=offset, length=len(line),
                                    sha256=hashlib.sha256(line).hexdigest(),
                                    record=line.decode('utf-8')))
            offset += len(line)
        results.append(dict(path=relative, file_size=size, tail_start=start,
                            bytes_read=len(raw), tail_sha256=hashlib.sha256(raw).hexdigest(),
                            truncated_history=start > 0, matches=matches))
    result = dict(captured_at=datetime.now(timezone.utc).isoformat(), journals=results,
                  exact_identity_search=True, whole_history_searched=False,
                  absence_outside_tails_inferred=False, exchange_requests=0,
                  runtime_writes=0, source_policy_changes=0)
    with args.output.open('x') as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
    print(json.dumps(dict(bytes_read=sum(r['bytes_read'] for r in results),
                          matches={r['path']:len(r['matches']) for r in results})))


if __name__ == '__main__':
    main()
