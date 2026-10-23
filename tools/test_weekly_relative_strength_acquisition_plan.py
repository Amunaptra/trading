from datetime import datetime,timezone
import unittest
from tools.plan_weekly_relative_strength_acquisition import make_plan,months_between


class AcquisitionPlanTests(unittest.TestCase):
    def test_months_cross_year(self):
        self.assertEqual(months_between(datetime(2025,12,31,tzinfo=timezone.utc),datetime(2026,2,1,tzinfo=timezone.utc)),['2025-12','2026-01','2026-02'])

    def test_month_boundary_formation_and_funding_differ(self):
        coverage={'weeks':[dict(decision_utc='2026-06-01T00:00:00+00:00',legs=[dict(symbol='BTCUSDT',side='long',exit_bar_valid=False,funding_events=0)])]}
        plan=make_plan(coverage)
        self.assertEqual([(t['kind'],t['month']) for t in plan['tasks']],[('fundingRate','2026-06'),('klines','2026-05'),('klines','2026-06')])

    def test_outcome_coverage_does_not_change_acquisition(self):
        a={'weeks':[dict(decision_utc='2026-05-04T00:00:00+00:00',legs=[dict(symbol='BTCUSDT',side='short',exit_bar_valid=False)])]}
        b={'weeks':[dict(decision_utc='2026-05-04T00:00:00+00:00',legs=[dict(symbol='BTCUSDT',side='short',exit_bar_valid=True)])]}
        self.assertEqual(make_plan(a),make_plan(b))

    def test_unicode_symbol_preserved(self):
        coverage={'weeks':[dict(decision_utc='2026-05-04T00:00:00+00:00',legs=[dict(symbol='币安人生USDT',side='long')])]}
        self.assertTrue(all('币安人生USDT' in t['url'] for t in make_plan(coverage)['tasks']))

    def test_unsafe_symbol_rejected(self):
        with self.assertRaises(ValueError):make_plan({'weeks':[dict(decision_utc='2026-05-04T00:00:00+00:00',legs=[dict(symbol='../USDT',side='long')])]})


if __name__=='__main__':unittest.main()
