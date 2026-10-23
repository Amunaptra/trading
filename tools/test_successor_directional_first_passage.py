import copy
import unittest
from tools.analyze_successor_directional_first_passage import classify


def case(side='long'):
    sign=1 if side=='long' else -1
    g=dict(candidate='id',symbol='TEST',side=side,outcome='stop',filled_entry='100',
           raw_stop=str(100-sign),emitted_stop=str(100-sign),emitted_target=str(100+2*sign))
    m=dict(candidate='id',symbol='TEST',side=side,outcome='stop',actual_entry='100',entry_ms=0,
           exit_ms=60000,net='-1',ok=True,complete_grid=True,market_environment='binance_futures_demo',
           interval_ms=60000,bars=[dict(open_time=0,close_time=59999,open=100,high=100.5,low=99.5,close=100),
             dict(open_time=60000,close_time=119999,open=100,high=101.1 if sign>0 else 100.5,
                  low=99.5 if sign>0 else 98.9,close=100.5 if sign>0 else 99.5),
             dict(open_time=120000,close_time=179999,open=100,high=100.5 if sign>0 else 101.1,
                  low=98.9 if sign>0 else 99.5,close=99.5 if sign>0 else 100.5),
             dict(open_time=7200000,close_time=7259999,open=100,high=100.5,low=99.5,close=100)])
    # Complete minute grid is required even though only these prices matter.
    known={b['open_time']:b for b in m['bars']}
    m['bars']=[known.get(t,dict(open_time=t,close_time=t+59999,open=100,high=100.5,low=99.5,close=100)) for t in range(0,7200001,60000)]
    return m,g


class DirectionalTests(unittest.TestCase):
    def test_symmetric_touch_before_original_stop_both_directions(self):
        for side in ('long','short'):
            m,g=case(side);r=classify(m,g)
            self.assertEqual(r['symmetric_state'],'TARGET_FIRST')
            self.assertEqual(r['original_state'],'STOP_FIRST')
            self.assertEqual(r['frozen_emitted_stop'],g['emitted_stop'])

    def test_input_immutable(self):
        m,g=case();before=copy.deepcopy((m,g));classify(m,g)
        self.assertEqual((m,g),before)

    def test_gap_is_not_fill(self):
        m,g=case();m['bars'][1].update(open=101.05,high=101.1,low=100.5,close=101)
        self.assertEqual(classify(m,g)['symmetric_state'],'OPEN_GAP_TOUCH_NOT_FILL')

    def test_partial_entry_unknown(self):
        m,g=case();m['entry_ms']=30000;m['bars'][0]['high']=101.1
        self.assertEqual(classify(m,g)['symmetric_state'],'ENTRY_PARTIAL_AMBIGUOUS')

    def test_wrong_owner_rejected(self):
        m,g=case();g['candidate']='wrong'
        with self.assertRaises(ValueError):classify(m,g)


if __name__ == '__main__': unittest.main()
