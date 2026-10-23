import unittest
from tools.probe_successor_exit_unit_contract import probe
from execution_layer_v4.profit_lock_mirror_once import usdt_profit_lock_candidate


class ExitUnitTests(unittest.TestCase):
    def test_same_r_stage_differs_under_dollar_policy(self):
        cfg=dict(profit_lock_mirror=dict(usdt_profit_lock=dict(enabled=True,primary=True,
            require_min_unrealized_r=False,fee_buffer_usdt_by_timeframe=dict(default='.08'))))
        rows=probe(usdt_profit_lock_candidate,cfg)
        for side in ('long','short'):
            group=[r for r in rows if r['side']==side]
            self.assertEqual([False,False,False,True],[r['active'] for r in group])
            self.assertEqual('.5',group[-1]['synthetic_unrealized_r'])
            # At $2 gross, the inherited $.08 leaves $1.92 net: the $2 tier
            # is NOT reached. The $.75 net lock plus buffer is $.83 / $4 risk.
            self.assertEqual('0.08',group[-1]['native_output']['fee_buffer_usdt'])
            self.assertEqual('0.2075',group[-1]['locked_r'])

if __name__=='__main__':unittest.main()
