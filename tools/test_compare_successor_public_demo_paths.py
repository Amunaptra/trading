import unittest
from tools.compare_successor_public_demo_paths import aggregate_demo,compare


def fixture():
    ident=dict(candidate='a',symbol='TEST',side='long',outcome='stop')
    demo=dict(**ident,ok=True,complete_grid=True,entry_ms=7000,exit_ms=20000,
        actual_entry=100,original_stop=99,interval_ms=60000,
        bars=[dict(open_time=i*60000,close_time=(i+1)*60000-1,high=100.2,low=98.9,close=99.5) for i in range(5)])
    public=dict(**ident,causal_pre_bars=[],public_post_bars=[dict(close_time=299999,high=100.3,low=99.1,close=99.7)],conflicting_close_times=[])
    owner=dict(**ident,stop_legs=[dict(client_algo_id='v4stop_a',working_type='MARK_PRICE',stop_price=99)],
        target_legs=[dict(clientAlgoId='v4tp1_a',workingType='MARK_PRICE',triggerPrice=102)])
    return public,demo,owner


class CompareTests(unittest.TestCase):
    def test_mark_only_touch_is_distinguished(self):
        row=compare(*fixture())
        self.assertTrue(row['stop_seen_demo_mark_not_public'])
        self.assertIn('NOT_EXACT',row['window_role'])

    def test_same_blocks_not_minute_vs_five_minute_mfe(self):
        p,d,o=fixture();d['bars'][-1]['high']=103
        self.assertEqual(3,compare(p,d,o)['demo_mark_mfe_upper_same5m_r'])

    def test_missing_aligned_mark_minute_not_fallback(self):
        p,d,o=fixture();d['bars'].pop()
        with self.assertRaisesRegex(ValueError,'incomplete'):compare(p,d,o)

    def test_public_conflict_not_silently_used(self):
        p,d,o=fixture();p['conflicting_close_times']=[299999]
        with self.assertRaisesRegex(ValueError,'conflict'):compare(p,d,o)

if __name__=='__main__':unittest.main()
