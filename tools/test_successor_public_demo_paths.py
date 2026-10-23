import copy,unittest
from tools.compare_successor_close_returns import measure,analyze


class PathComparisonTests(unittest.TestCase):
    def fixture(self,side='long'):
        mark=dict(candidate='x',symbol='X',side=side,outcome='stop',ok=True,complete_grid=True,exit_ms=620000,
                  bars=[dict(close_time=299999,close='100'),dict(close_time=599999,close='102')])
        source=dict(candidate='x',symbol='X',side=side,pattern=dict(signal_close_time=299999,signal_reference='10',stop_price='9' if side=='long' else '11'))
        public=dict(candidate='x',symbol='X',side=side,closed_post_bars=[dict(close_time=599999,close='12')])
        return mark,source,public

    def test_own_origin_cancels_level_basis(self):
        r=measure(*self.fixture());self.assertEqual(r['pairs'][0]['demo_minus_public_r'],'0')

    def test_mirror_direction(self):
        r=measure(*self.fixture('short'));self.assertEqual(r['pairs'][0]['public_return_r'],'-2')

    def test_exit_future_excluded(self):
        m,s,p=self.fixture();before=measure(m,s,p);m['bars'].append(dict(close_time=899999,close='1000'));p['closed_post_bars'].append(dict(close_time=899999,close='1'))
        self.assertEqual(before,measure(m,s,p))

    def test_missing_match_explicit(self):
        m,s,p=self.fixture();p['closed_post_bars']=[]
        self.assertEqual(measure(m,s,p)['quality'],'NO_MATCHED_FULL_5M_CLOSE')

    def test_duplicate_clock_rejected(self):
        m,s,p=self.fixture();m['bars'].append(copy.deepcopy(m['bars'][0]))
        with self.assertRaisesRegex(ValueError,'duplicate_clock'):measure(m,s,p)

    def test_population_identity_rejected(self):
        m,s,p=self.fixture();p['candidate']='y'
        with self.assertRaisesRegex(ValueError,'population_identity'):analyze(*[dict(rows=[r]) for r in (m,s,p)])

    def test_nonfinite_rejected(self):
        m,s,p=self.fixture();p['closed_post_bars'][0]['close']='NaN'
        with self.assertRaisesRegex(ValueError,'invalid_price'):measure(m,s,p)

    def test_outcome_does_not_change_pairs(self):
        m,s,p=self.fixture();before=measure(m,s,p)['pairs'];m['outcome']='tp1'
        self.assertEqual(before,measure(m,s,p)['pairs'])

    def test_conflicting_post_clock_not_selected(self):
        m,s,p=self.fixture();p['conflicting_close_times']=[599999]
        r=measure(m,s,p);self.assertEqual(r['pairs'],[])
        self.assertEqual(r['quality'],'UNKNOWN_CONFLICT')

    def test_conflicting_signal_price_not_selected(self):
        m,s,p=self.fixture();s['conflicting_close_times']=[299999]
        with self.assertRaisesRegex(ValueError,'signal_public_price_conflict'):measure(m,s,p)


if __name__=='__main__':unittest.main()
