from copy import deepcopy
import unittest
from tools.audit_successor_entry_information_use import decision


class InformationUseTests(unittest.TestCase):
    def fixture(self):
        five=300_000;end=12*five-1
        structure=dict(schema_version='CPCSuccessorCausalStructureV1',status='EVIDENCE_READY',
            closed_bar_only=True,runtime_authority='NONE',execution_authority='NONE',symbol='TESTUSDT',
            side='long',decision_time=end,source_1h_close=end,liquidity_context=dict(quote_volume_24h=11_000_000),
            momentum=dict(decay_ratio=.1,divergence='BEARISH'),movement=dict(impulse_age_bars=99),regime={})
        policy=dict(schema_version='CPCSuccessorEntryWindowPolicyV2',runtime_authority='NONE',
            execution_authority='NONE',eligible_for_execution=False,min_quote_volume_24h=10_000_000,
            base_bars=12,max_post_decision_bars=12,stop_structure_bars=3,gross_target_r=2,
            max_entry_extension_r=1,min_remaining_target_space_r=2.25)
        bars=[dict(open_time=i*five,close_time=(i+1)*five-1,open=100,high=102,low=99,close=101,volume=100) for i in range(12)]
        bars.append(dict(open_time=12*five,close_time=13*five-1,open=101,high=104,low=100,close=103,volume=100))
        return structure,bars,[dict(price=120,confirmed_at_ms=end)],policy,13*five

    def test_unused_metrics_invariance_and_immutability(self):
        args=self.fixture();before=deepcopy(args);base=decision(*args)
        self.assertEqual(base['status'],'ENTRY_WINDOW_OBSERVED')
        altered=deepcopy(args);altered[0].pop('momentum');altered[0].pop('movement')
        self.assertEqual(decision(*altered),base);self.assertEqual(args,before)

    def test_five_minute_volume_invariance(self):
        args=self.fixture();base=decision(*args)
        for b in args[1]:b['volume']=0
        self.assertEqual(decision(*args),base)

    def test_quote_volume_floor_still_consumed(self):
        args=self.fixture();args[0]['liquidity_context']['quote_volume_24h']=1
        self.assertEqual(decision(*args)['status'],'UNAVAILABLE')

    def test_cross_price_still_consumed(self):
        args=self.fixture();args[1][-1]['close']=101
        self.assertEqual(decision(*args)['status'],'WAIT_BREAKOUT')


if __name__=='__main__':unittest.main()
