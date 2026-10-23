"""Read a previously certified bounded tail; no market or financial writes."""
import hashlib
import json
from pathlib import Path

STAGE = Path('/tmp/successor_impulse_origin_20261010')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=False, allow_nan=False).encode()


def main():
    packet = json.loads((STAGE / 'successor_one_first_leg_decision_20261013_v1.json').read_bytes())
    rows = []
    previous = packet['first_predecessor']
    count = 0
    for span in packet['spans']:
        digest = hashlib.sha256()
        position = span['start']
        with Path(span['path']).open('rb') as stream:
            stream.seek(position)
            while position < span['end']:
                line = stream.readline(min(1000001, span['end'] - position))
                if not line.endswith(b'\n') or len(line) > 1000000:
                    raise ValueError('complete_bounded_row_required')
                position += len(line)
                digest.update(line)
                row = json.loads(line)
                record = row.pop('record_sha256')
                if row['previous_record_sha256'] != previous or hashlib.sha256(canonical(row)).hexdigest() != record:
                    raise ValueError('certified_tail_chain_changed')
                previous = record
                count += 1
                if row['kind'] == 'PATTERN_EVALUATION' and row['symbol'] == 'ONEUSDT':
                    rows.append(dict(record_sha256=record, event=row))
        if digest.hexdigest() != span['sha256']:
            raise ValueError('frozen_span_hash_changed')
    if count != packet['scanned_records'] or previous != packet['anchor']['head']['previous_record_sha256']:
        raise ValueError('frozen_terminal_changed')
    output = dict(rows=rows, certified_records=count, spans=packet['spans'],
                  anchor=packet['anchor'], genesis_verified=False,
                  earlier_than_span_unknown=True, market_requests=0, financial_writes=0)
    target = STAGE / 'successor_one_decision_trace_20261013_v1.json'
    with target.open('x', encoding='utf-8') as stream:
        json.dump(output, stream, sort_keys=True, indent=2)
    for row in rows:
        event = row['event']
        result = event['results']['short']
        print(json.dumps(dict(close=event['close_time'], decision=result.get('decision_time'),
                              status=result['status'], reasons=result['reason_codes'],
                              level=result.get('frozen_breakout_level'),
                              first=result.get('first_breakout_close_time'),
                              reference=result.get('signal_reference'),
                              admission=event.get('market_admission'))))


if __name__ == '__main__':
    main()
