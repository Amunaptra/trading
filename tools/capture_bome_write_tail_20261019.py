"""One bounded cold read of exact BOME write identities; no exchange calls."""
import hashlib
import json
from pathlib import Path

ROOT = Path('/mnt/SlotEng/Project/trading')
PATH = ROOT/'execution_layer_v4/runtime/exchange_write_events.jsonl'
OUT = Path('/tmp/bome_write_tail_20261019_v1.json')


def main():
    size = PATH.stat().st_size
    offset = max(0, size-4*1024**2)
    with PATH.open('rb') as stream:
        stream.seek(offset); raw = stream.read(size-offset)
    lines = raw.splitlines()
    if offset: lines = lines[1:]
    matches = []
    for line in lines:
        if not any(token in line for token in (b'sv2exit_227296804', b'v4stop_BOMEUSDT_e69a4d562059',
                  b'1000000246666931', b'op_bome_pending_227296804_1')): continue
        try: value = json.loads(line)
        except ValueError: continue
        matches.append(value)
        if len(matches) > 128: raise ValueError('exact_identity_row_bound')
    result = dict(source_size=size, offset=offset, bytes_read=len(raw),
                  chunk_sha256=hashlib.sha256(raw).hexdigest(), matches=matches,
                  exchange_requests=0, historical_full_scan=False)
    with OUT.open('x') as stream: json.dump(result, stream, indent=2, sort_keys=True)
    print(json.dumps(result))


if __name__ == '__main__': main()
