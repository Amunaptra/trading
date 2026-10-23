import unittest
from copy import deepcopy
from tools.replay_successor_formation_motifs import measure
from research_lab.cpc_successor_v1.tests import test_formation_motif_v3 as fixtures
from research_lab.cpc_successor_v1.formation_motif_v3 import FIVE


class ReplayTests(unittest.TestCase):
    def row(self):
        bars=fixtures.FormationTests().bars()
        last=bars[-1]['close_time']
        bars.append(dict(close_time=last+FIVE,open=103,high=103.2,low=102.8,close=103))
        cutoff=bars[-1]['close_time']+100
        return dict(candidate='test',symbol='TEST',side='long',outcome='stop',net='-1.2',
                    pattern=dict(as_of_ms=cutoff,signal_close_time=bars[-1]['close_time'],route='test'),
                    causal_pre_bars=[dict(b,received_at_ms=cutoff) for b in bars],conflicting_close_times=[])

    def test_first_cross_and_original_outcome_are_not_rewritten(self):
        r=self.row();result=measure(r)
        self.assertEqual(result['relation'],'FIRST_FORMATION_CROSS_AT_NATIVE_SIGNAL')
        self.assertEqual(result['outcome'],'stop');self.assertEqual(result['net'],'-1.2')
        self.assertFalse(result['observed']['eligible_for_execution'])

    def test_outcome_and_post_signal_prices_cannot_change_observer(self):
        r=self.row();a=measure(r);other=deepcopy(r)
        other.update(outcome='tp1',net='2.4')
        b=dict(other['causal_pre_bars'][-1]);b['close_time']+=FIVE;b['received_at_ms']+=FIVE
        other['causal_pre_bars'].append(b)
        self.assertEqual(a['observed'],measure(other)['observed'])

    def test_late_receipt_is_not_accepted(self):
        r=self.row();r['causal_pre_bars'][0]['received_at_ms']+=1
        with self.assertRaisesRegex(ValueError,'post_cutoff_receipt'):measure(r)

    def test_conflict_gap_and_missing_signal_are_unknown_inputs(self):
        for kind in ('conflict','gap','missing'):
            r=self.row()
            if kind=='conflict':r['conflicting_close_times']=[r['causal_pre_bars'][0]['close_time']]
            elif kind=='gap':r['causal_pre_bars'].pop(3)
            else:r['causal_pre_bars'].pop()
            with self.assertRaises(ValueError):measure(r)

    def test_duplicate_identical_bar_is_idempotent(self):
        r=self.row();original=measure(r)
        r['causal_pre_bars'].insert(2,dict(r['causal_pre_bars'][1]))
        self.assertEqual(original,measure(r))


if __name__=='__main__':unittest.main()
