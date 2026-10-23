import unittest
from copy import deepcopy
from tools.freeze_successor_remaining_natural_closures import select,summaries


class RemainingTests(unittest.TestCase):
    def fixture(self):
        return dict(parity=dict(ok=True),closed_trades=[dict(engine='cpc_successor_entry_v2',evaluation_eligible=True,
            successor_candidate_id='new',opened_at='2026-10-10T01:00:00+00:00',closed_at='2026-10-10T02:00:00+00:00',
            side='long',outcome='stop',net_pnl_usdt='-1')])

    def test_outcome_does_not_select_cohort_and_carryover_is_kept(self):
        x=self.fixture();old=dict(x['closed_trades'][0],successor_candidate_id='carry',opened_at='2026-10-09T22:00:00+00:00')
        x['closed_trades'].append(old);a=select(x,set())
        self.assertEqual({r['cohort'] for r in a},{'AFTER_CUTOFF_OPEN_AND_CLOSE','PREEXISTING_OR_DELAYED_CLOSURE'})
        for r in x['closed_trades']:r.update(outcome='tp1',net_pnl_usdt='2')
        b=select(x,set());self.assertEqual([(r['successor_candidate_id'],r['cohort']) for r in a],[(r['successor_candidate_id'],r['cohort']) for r in b])

    def test_known_and_noneligible_not_doublecounted(self):
        x=self.fixture();self.assertEqual(select(x,{'new'}),[])
        x['closed_trades'][0]['evaluation_eligible']=False;self.assertEqual(select(x,set()),[])

    def test_parity_duplicate_and_reversed_clock_fail(self):
        for mode in ('parity','duplicate','clock'):
            x=self.fixture()
            if mode=='parity':x['parity']['ok']=False
            elif mode=='duplicate':x['closed_trades'].append(deepcopy(x['closed_trades'][0]))
            else:x['closed_trades'][0]['closed_at']='2026-10-09T00:00:00+00:00'
            with self.assertRaises(ValueError):select(x,set())

    def test_all_side_and_cohort_totals_preserve_net(self):
        rows=select(self.fixture(),set());a=summaries(rows)
        self.assertEqual(a[0]['n'],1);self.assertEqual(a[0]['net'],'-1')


if __name__=='__main__':unittest.main()
