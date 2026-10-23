from copy import deepcopy
import unittest
from research_lab.alpha_program_v1.lagged_funding_event_v1 import FIVE,proposals,capacity,nominal_clock

HOUR=3600000
T=24*HOUR


def history(rate='.002',symbol='AAAUSDT'):
    return [dict(symbol=symbol,timestamp=8*HOUR+1,funding_rate='.0001'),
            dict(symbol=symbol,timestamp=16*HOUR+1,funding_rate=rate)]


def generate(rows,asof=T+8*HOUR):
    return proposals(rows,entry_from_ms=T-FIVE,entry_until_ms=T-FIVE+1,as_of_ms=asof)


class LaggedFundingEventTest(unittest.TestCase):
    def test_positive_lag_short_and_past_clock_jitter(self):
        rows=generate(history())['proposals']
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['side'],'short')
        self.assertEqual((rows[0]['entry_ms'],rows[0]['predicted_payment_ms'],rows[0]['exit_ms']),(T-FIVE,T,T+FIVE))
        self.assertFalse(rows[0]['eligible_for_execution'])

    def test_negative_lag_long(self):
        self.assertEqual(generate(history('-.002'))['proposals'][0]['side'],'long')

    def test_exact_cost_hurdle_not_positive(self):
        self.assertEqual(generate(history('.001'))['proposals'],[])
        self.assertEqual(generate(history('-.001'))['proposals'],[])

    def test_future_payment_sign_never_selects_current_side(self):
        original=generate(history())['proposals']
        changed=generate(history()+[dict(symbol='AAAUSDT',timestamp=T+1,funding_rate='-.5')])['proposals']
        self.assertEqual(original,changed)

    def test_future_after_asof_cannot_change_decisions(self):
        original=generate(history(),asof=T)['proposals']
        changed=generate(history()+[dict(symbol='AAAUSDT',timestamp=T+1,funding_rate='-.5')],asof=T)['proposals']
        self.assertEqual(original,changed)

    def test_obsolete_forecast_cancelled_only_on_pre_entry_knowledge(self):
        old=generate(history())['proposals'][0]
        result=generate(history()+[dict(symbol='AAAUSDT',timestamp=20*HOUR+1,funding_rate='.002')])
        self.assertEqual(len(result['proposals']),1)
        self.assertNotEqual(result['proposals'][0]['candidate'],old['candidate'])
        self.assertEqual(result['proposals'][0]['latest_observed_payment_ms'],20*HOUR+1)
        self.assertEqual(result['reasons']['forecast_superseded_before_entry'],1)

    def test_next_actual_payment_not_required_for_proposal(self):
        self.assertEqual(len(generate(history())['proposals']),1)

    def test_duplicate_payment_is_not_silently_last_wins(self):
        rows=history();rows.append(dict(rows[0]))
        with self.assertRaisesRegex(ValueError,'duplicate_observed_payment'):generate(rows)

    def test_nominal_alias_is_explicit_error(self):
        rows=[dict(symbol='AAAUSDT',timestamp=HOUR+1,funding_rate='.002'),
              dict(symbol='AAAUSDT',timestamp=HOUR+2,funding_rate='.003')]
        with self.assertRaisesRegex(ValueError,'aliased_or_nonpositive_nominal_interval'):generate(rows)

    def test_deterministic_max_ten_capacity_not_financial_authority(self):
        plans=[]
        for i in range(12):plans+=generate(history('.002',f'COIN{i:02d}USDT'))['proposals']
        result=capacity(list(reversed(plans)))
        self.assertEqual(len(result['selected']),10);self.assertEqual(len(result['exclusions']),2)
        self.assertEqual([r['symbol'] for r in result['selected']],[f'COIN{i:02d}USDT' for i in range(10)])
        self.assertFalse(result['eligible_for_execution']);self.assertEqual(result['max_notional_usdt'],'100')

    def test_replay_does_not_mutate_inputs(self):
        rows=history();before=deepcopy(rows);first=generate(rows)
        self.assertEqual(rows,before);self.assertEqual(first,generate(rows))

    def test_nearest_clock_half_up_not_outcome_fit(self):
        self.assertEqual(nominal_clock(HOUR+1),HOUR)
        self.assertEqual(nominal_clock(HOUR+FIVE//2),HOUR+FIVE)


if __name__=='__main__':unittest.main()
