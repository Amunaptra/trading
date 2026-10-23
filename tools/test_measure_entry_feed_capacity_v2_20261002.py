import hashlib
import json
import unittest

from tools.measure_entry_feed_capacity_v2_20261002 import distribution, summarize


def chain(rows):
    previous = None
    raw = b''
    for row in rows:
        row = dict(row, previous_record_sha256=previous)
        previous = hashlib.sha256(json.dumps(row, sort_keys=True, separators=(',', ':'),
            ensure_ascii=False, allow_nan=False).encode()).hexdigest()
        row['record_sha256'] = previous
        raw += json.dumps(row).encode()+b'\n'
    return raw


class SurveyTests(unittest.TestCase):
    def test_latest_generation_only_and_timing(self):
        rows = [dict(kind='PILOT_STARTED', recorded_at_ms=0, symbols=['OLD']),
                dict(kind='PILOT_STARTED', recorded_at_ms=100, symbols=['AAA']),
                dict(kind='LIVE_CLOSED_RECEIPT', recorded_at_ms=220,
                     receipt=dict(received_at_ms=210, close_time=200)),
                dict(kind='PATTERN_EVALUATION', recorded_at_ms=225, close_time=200,
                     evaluated_at_ms=224, results={'long': {'status': 'WAIT_CONTEXT'}}),
                dict(kind='CONTEXT_FROZEN', recorded_at_ms=250, receipt_cutoff_ms=230,
                     decision_time=99)]
        result = summarize(chain(rows))
        self.assertEqual(result['rows'], 4)
        self.assertEqual(result['receipt_delay_ms']['maximum'], 10)
        self.assertEqual(result['evaluation_from_close_ms']['maximum'], 24)
        self.assertEqual(result['context_serial_sweeps'][0]['serial_span_ms'], 20)
        self.assertEqual(result['wait_context_side_results'], 1)

    def test_changed_hash_is_rejected(self):
        raw = chain([dict(kind='PILOT_STARTED', recorded_at_ms=0, symbols=['AAA'])])
        with self.assertRaisesRegex(ValueError, 'chain_invalid'):
            summarize(raw.replace(b'AAA', b'BBB'))

    def test_partial_line_and_missing_generation_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'partial_line'):
            summarize(b'{}')
        with self.assertRaisesRegex(ValueError, 'generation_missing'):
            summarize(chain([dict(kind='OTHER', recorded_at_ms=0)]))

    def test_empty_distribution_is_not_zero_latency(self):
        self.assertIsNone(distribution([])['p95'])


if __name__ == '__main__':
    unittest.main()
