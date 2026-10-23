import copy
import json
from pathlib import Path
import unittest

from research_lab.cpc_successor_v1.entry_window_v2 import build_entry_window, confirmed_barriers

POLICY = json.loads((Path(__file__).resolve().parents[2] / 'config/cpc_successor_entry_window_v2.json').read_text())
DECISION = 12*300000-1


def fixture(side='long'):
    structure = {'schema_version': 'CPCSuccessorCausalStructureV1',
        'symbol': 'AAAUSDT', 'side': side, 'decision_time': DECISION,
        'source_1h_close': DECISION, 'closed_bar_only': True, 'status': 'EVIDENCE_READY',
        'runtime_authority': 'NONE', 'execution_authority': 'NONE',
        'regime': {'direction': 'DOWN' if side == 'long' else 'UP', 'confidence': .2},
        'liquidity_context': {'quote_volume_24h': 20000000}}
    bars = [{'open_time': i*300000, 'close_time': (i+1)*300000-1,
             'open': 100, 'high': 101, 'low': 99, 'close': 100} for i in range(12)]
    bars.append({'open_time': 12*300000, 'close_time': 13*300000-1,
        'open': 100, 'high': 103 if side == 'long' else 101,
        'low': 99 if side == 'long' else 97, 'close': 102 if side == 'long' else 98})
    barriers = [{'price': 120 if side == 'long' else 80, 'confirmed_at_ms': DECISION}]
    return structure, bars, barriers


class EntryWindowV2Tests(unittest.TestCase):
    def test_last_allowed_closed_bar_has_real_receipt_delay_not_an_extra_bar(self):
        s,b,p=fixture()
        b=b[:12]
        for i in range(12,23):
            b.append(dict(b[0],open_time=i*300000,close_time=(i+1)*300000-1))
        b.append(dict(b[0],open_time=23*300000,close_time=24*300000-1,
            open=100,high=103,low=99,close=102))
        r=build_entry_window(structure=s,closed_5m_bars=b,barriers=p,policy=POLICY,
            as_of_ms=b[-1]['close_time']+200)
        self.assertEqual(r['status'],'ENTRY_WINDOW_OBSERVED',r)
        r=build_entry_window(structure=s,closed_5m_bars=b,barriers=p,policy=POLICY,
            as_of_ms=b[-1]['close_time']+300000)
        self.assertEqual(r['status'],'UNAVAILABLE')

    def run_window(self, side='long', modify=None):
        s, b, p = fixture(side)
        if modify:
            modify(s, b, p)
        return build_entry_window(structure=s, closed_5m_bars=b, barriers=p,
                                  policy=POLICY, as_of_ms=b[-1]['close_time'])

    def test_low_opposite_hourly_regime_does_not_erase_closed_5m_window(self):
        for side in ('long', 'short'):
            r = self.run_window(side)
            self.assertEqual(r['status'], 'ENTRY_WINDOW_OBSERVED')
            self.assertEqual(r['regime_context']['confidence'], .2)
            self.assertFalse(r['eligible_for_execution'])
            self.assertFalse(r['economic_validation'])
            self.assertEqual(r['market_quality_status'], 'NOT_JOINED_BOOK_DEPTH_FEES_RECEIPTS_REQUIRED')

    def test_unclosed_breakout_does_not_leak(self):
        s, b, p = fixture()
        r = build_entry_window(structure=s, closed_5m_bars=b, barriers=p, policy=POLICY, as_of_ms=DECISION)
        self.assertEqual(r['status'], 'WAIT_BREAKOUT')

    def test_old_breakout_is_not_a_new_entry(self):
        def modify(s,b,p):
            b.append(dict(b[-1], open_time=13*300000, close_time=14*300000-1,
                          open=102, high=104, low=102, close=103))
        self.assertEqual(self.run_window(modify=modify)['status'], 'WAIT_RETEST')

    def test_current_wick_retest_and_closed_reclaim(self):
        def modify(s,b,p):
            b.append(dict(b[-1], open_time=13*300000, close_time=14*300000-1,
                          open=101, high=103, low=100.5, close=102))
        r = self.run_window(modify=modify)
        self.assertEqual(r['status'], 'ENTRY_WINDOW_OBSERVED')
        self.assertEqual(r['route'], 'CLOSED_5M_RETEST_RECLAIM')

    def test_closed_base_failure_invalidates_even_without_a_retest(self):
        for side in ('long', 'short'):
            def modify(s,b,p):
                b.append(dict(b[-1], open_time=13*300000, close_time=14*300000-1,
                              open=102 if side == 'long' else 98,
                              high=103, low=97, close=100))
            r = self.run_window(side, modify)
            self.assertEqual(r['status'], 'INVALIDATED')
            self.assertEqual(r['reason_codes'], ['closed_back_inside_frozen_base'])

    def test_missing_room_not_normalized_to_infinity(self):
        r = self.run_window(modify=lambda s,b,p: p.clear())
        self.assertEqual(r['status'], 'WAIT_GEOMETRY')
        self.assertIsNone(r['remaining_target_space_r'])

    def test_missing_latest_bar_is_not_stale_entry(self):
        s,b,p = fixture()
        r = build_entry_window(structure=s, closed_5m_bars=b, barriers=p, policy=POLICY,
                               as_of_ms=b[-1]['close_time']+300000)
        self.assertEqual(r['reason_codes'], ['latest_closed_5m_missing'])

    def test_duplicate_future_barrier_and_authority_fail_closed(self):
        cases = [lambda s,b,p: b.append(copy.deepcopy(b[-1])),
                 lambda s,b,p: p[0].update(confirmed_at_ms=DECISION+1),
                 lambda s,b,p: s.update(execution_authority='DEMO')]
        for case in cases:
            self.assertEqual(self.run_window(modify=case)['status'], 'UNAVAILABLE')

    def test_barriers_require_two_already_closed_right_bars(self):
        rows = [{'high': v, 'low': v-1, 'open': v-0.5, 'close': v-0.5,
                 'open_time': i*3600000, 'close_time': (i+1)*3600000-1}
                for i,v in enumerate([2,3,6,3,2])]
        # Too little context cannot pretend the right-hand confirmation exists.
        with self.assertRaises(ValueError):
            confirmed_barriers(rows, rows[3]['close_time'], 'long')
        result = confirmed_barriers(rows, rows[4]['close_time'], 'long')
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['price'], 6)
        self.assertEqual(result[0]['confirmed_at_ms'], rows[4]['close_time'])
        self.assertEqual(result[0]['lifecycle_state'], 'UNBROKEN_SINCE_CONFIRMATION')

    def test_selected_barrier_provenance_survives_entry_calculation(self):
        def modify(s,b,p):
            p[0].update(barrier_id='frozen:test', lifecycle_state='CROSSED_AND_RETURNED',
                        closed_breach_count=97, age_hours=137)
        result = self.run_window(modify=modify)
        self.assertEqual(result['barrier_evidence']['closed_breach_count'], 97)
        self.assertEqual(result['barrier_evidence']['barrier_id'], 'frozen:test')
        self.assertEqual(result['barrier_price'], 120)
