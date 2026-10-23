from unittest import TestCase
from tools.analyze_successor_signal_price_paths import path


class PricePathTests(TestCase):
    def sample(self,high,low):return dict(close_time=599999,high=high,low=low)
    def plan(self):return dict(entry_reference='100',risk_distance='1',stop_price='99',target_price='102',original_close_time=299999)
    def test_public_target_not_called_net_profit(self):
        p=path(self.plan(),[self.sample(103,100)],'long')
        self.assertEqual(p['status'],'PUBLIC_TARGET_LEVEL_FIRST');self.assertEqual(p['net_pnl'],'NOT_COMPUTED')
    def test_same_bar_order_not_guessed(self):
        self.assertEqual(path(self.plan(),[self.sample(103,98)],'long')['status'],'AMBIGUOUS_SAME_BAR_BOTH_LEVELS')
    def test_no_future_bar_censored_not_loss(self):
        self.assertEqual(path(self.plan(),[],'long')['status'],'CENSORED_AT_RETAINED_PREFIX_END')
    def test_short_mirror(self):
        p=dict(self.plan(),stop_price='101',target_price='98')
        self.assertEqual(path(p,[self.sample(100,97)],'short')['status'],'PUBLIC_TARGET_LEVEL_FIRST')
