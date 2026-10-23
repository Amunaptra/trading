import copy
import unittest
from tools.summarize_successor_minute_timing import summarize_rows


def branch(at=None,price=None,state='TARGET_FIRST'):
    return dict(plan=dict(signal_close=at,stop='99') if at is not None else None,
        source_state=dict(state='ENTRY' if at is not None else 'NO_ENTRY'),
        path=dict(state=state if at is not None else 'NO_ENTRY',gross_bp=price+10 if price is not None else None,
            stress_bp=price,exit_close=at+60000 if at is not None else None))


class MinuteSummaryTests(unittest.TestCase):
    def test_early_only_retained_and_non_entry_not_profit_zero(self):
        rows=[dict(side='long',decision_time=0,arm_state='ARMED',branches=dict(
            MINUTE=branch(59999,20),WAIT_SAME_STOP=branch(),LEGACY5M=branch()))]
        r=summarize_rows(rows)
        self.assertEqual(r['coverage']['long']['MINUTE_ONLY'],1)
        legacy=next(g for g in r['groups'] if g['month']=='ALL' and g['branch']=='LEGACY5M')
        self.assertEqual(legacy['known'],0);self.assertIsNone(legacy['stressed_price_bp_mean'])
        self.assertEqual(r['paired_controlled_wait'],[])

    def test_same_time_and_real_wait_separated_unknown_not_paired(self):
        rows=[]
        for at,wait,known in ((59999,299999,True),(299999,299999,True),(359999,599999,False)):
            rows.append(dict(side='long',decision_time=0,arm_state='ARMED',branches=dict(
                MINUTE=branch(at,20 if known else None),WAIT_SAME_STOP=branch(wait,10),LEGACY5M=branch(wait,10))))
        r=summarize_rows(rows)
        self.assertEqual({p['clock']:p['n'] for p in r['paired_controlled_wait']},{'SAME_TIME':1,'WAIT_1_TO_4_MIN':1})
        self.assertTrue(all(p['early_minus_wait_mean_bp']==10 for p in r['paired_controlled_wait']))

    def test_changed_controlled_stop_rejected(self):
        rows=[dict(side='long',decision_time=0,arm_state='ARMED',branches=dict(
            MINUTE=branch(59999,20),WAIT_SAME_STOP=branch(299999,10),LEGACY5M=branch()))]
        rows[0]['branches']['WAIT_SAME_STOP']['plan']['stop']='98'
        with self.assertRaisesRegex(ValueError,'wait_identity'):summarize_rows(rows)


if __name__=='__main__':unittest.main()
