from copy import deepcopy
import json,sqlite3
from unittest import TestCase
from tools.analyze_successor_context_counterfactual import analyze


class ContextCounterfactualTests(TestCase):
    def fixture(self,future=True):
        db=sqlite3.connect(':memory:');self.addCleanup(db.close)
        db.execute('CREATE TABLE receipts(symbol,close_time,record_hash,payload)')
        bars=[dict(close_time=299999,open=100,high=101,low=99,close=100)]
        if future:bars.append(dict(close_time=599999,open=100,high=102.5,low=99.5,close=102))
        for i,b in enumerate(bars):db.execute('INSERT INTO receipts VALUES(?,?,?,?)',('TEST0USDT',b['close_time'],str(i),json.dumps(b)))
        rows=[dict(symbol=f'TEST{i}USDT',close_time=299999,evaluated_at_ms=300001,context_rebuilt=False) for i in range(416)]
        rows[0].update(context_rebuilt=True,counterfactual_patterns=dict(long=dict(status='ENTRY_WINDOW_OBSERVED',
            signal_close_time=299999,signal_reference=100,risk_distance=1,stop_price=99,target_price=102),
            short=dict(status='WAIT_BREAKOUT')))
        return dict(rows=rows,selection='ALL_FROZEN_416_WAIT_CONTEXT_EVENTS'),db,dict(rows=[])

    def test_reconstructed_target_does_not_become_actual_fill_or_cache_proof(self):
        replay,db,actual=self.fixture();out=analyze(replay,db,actual)
        self.assertEqual(out['groups']['ALL']['public_paths'],dict(PUBLIC_TARGET_LEVEL_FIRST=1))
        self.assertFalse(out['original_cache_readiness_proved']);self.assertFalse(out['lost_executions_proved'])
        self.assertEqual(out['hypothetical_entry_count_not_fills'],1)

    def test_censored_keeps_both_bracket_alternatives(self):
        replay,db,actual=self.fixture(False);out=analyze(replay,db,actual)
        sums=out['groups']['ALL']['ideal_fixed_bracket_component_sums']
        self.assertEqual((sums['lower_trigger_r'],sums['upper_trigger_r']),('-1','2'))

    def test_duplicate_or_partial_original_work_is_not_accepted(self):
        replay,db,actual=self.fixture();replay['rows'][1]=deepcopy(replay['rows'][0])
        with self.assertRaisesRegex(ValueError,'duplicate'):analyze(replay,db,actual)
        replay,db,actual=self.fixture();replay['rows'].pop()
        with self.assertRaisesRegex(ValueError,'all_wait'):analyze(replay,db,actual)

    def test_actual_source_overlap_not_counted_as_additional_opportunity(self):
        replay,db,actual=self.fixture();actual['rows']=[dict(symbol='TEST0USDT',side='long',close_time=299999)]
        with self.assertRaisesRegex(ValueError,'additional'):analyze(replay,db,actual)
