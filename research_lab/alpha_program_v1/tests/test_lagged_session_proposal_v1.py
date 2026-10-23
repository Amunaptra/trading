from copy import deepcopy
from datetime import datetime,timezone
import unittest
from research_lab.alpha_program_v1.lagged_session_proposal_v1 import HOUR,propose

T=int(datetime(2026,3,3,8,tzinfo=timezone.utc).timestamp()*1000)


def bars(symbol='BTCUSDT',entry=T):
    return [dict(symbol=symbol,open_time=entry-25*HOUR+i*HOUR,close_time=entry-24*HOUR-1+i*HOUR,
                 close=str(100+i),closed=True) for i in range(13)]


class SessionProposalTests(unittest.TestCase):
    def test_reversal_uses_prior_same_session_not_latest_opposite(self):
        rows=bars()+[dict(symbol='BTCUSDT',open_time=T-HOUR,close_time=T-1,close='1',closed=True)]
        result=propose(symbol='BTCUSDT',entry_ms=T,as_of_ms=T,closed_hourly_bars=rows)
        self.assertEqual(result['side'],'short')
        self.assertEqual(result['latest_input_close_ms'],T-12*HOUR-1)
        self.assertFalse(result['eligible_for_execution'])

    def test_zero_return_is_flat(self):
        rows=bars()
        for row in rows:row['close']='100'
        self.assertEqual(propose(symbol='BTCUSDT',entry_ms=T,as_of_ms=T,closed_hourly_bars=rows)['side'],'flat')

    def test_missing_internal_bar_not_interpolated(self):
        rows=bars();rows.pop(4)
        self.assertEqual(propose(symbol='BTCUSDT',entry_ms=T,as_of_ms=T,closed_hourly_bars=rows)['reason'],'same_session_history_missing')

    def test_future_data_do_not_change_observed_proposal(self):
        rows=bars();before=deepcopy(rows)
        expected=propose(symbol='BTCUSDT',entry_ms=T,as_of_ms=T,closed_hourly_bars=rows)
        rows.append(dict(symbol='BTCUSDT',close_time=T+HOUR-1,close='999',closed=False))
        self.assertEqual(expected,propose(symbol='BTCUSDT',entry_ms=T,as_of_ms=T,closed_hourly_bars=rows))
        self.assertEqual(before,bars())

    def test_reversal_requires_closed_bars(self):
        rows=bars();rows[3]['closed']=False
        self.assertEqual(propose(symbol='BTCUSDT',entry_ms=T,as_of_ms=T,closed_hourly_bars=rows)['status'],'UNAVAILABLE')

    def test_eth_source_order_is_night_long_day_reversal(self):
        entry=T+9*HOUR
        result=propose(symbol='ETHUSDT',entry_ms=entry,as_of_ms=entry,closed_hourly_bars=[])
        self.assertEqual(result['side'],'long');self.assertIsNone(result['latest_input_close_ms'])
        day=T-3*HOUR
        result=propose(symbol='ETHUSDT',entry_ms=day,as_of_ms=day,closed_hourly_bars=bars('ETHUSDT',day))
        self.assertEqual(result['side'],'short');self.assertEqual(result['rule'],'reversal')

    def test_no_unpublished_cutoff_or_coin(self):
        for symbol,time in [('BTCUSDT',T+HOUR),('SOLUSDT',T)]:
            self.assertEqual(propose(symbol=symbol,entry_ms=time,as_of_ms=time,closed_hourly_bars=[])['status'],'UNAVAILABLE')

    def test_duplicate_history_not_silently_overwritten(self):
        rows=bars();rows.append(dict(rows[0]))
        self.assertEqual(propose(symbol='BTCUSDT',entry_ms=T,as_of_ms=T,closed_hourly_bars=rows)['reason'],'duplicate_closed_source')

    def test_negative_prior_return_reverses_long(self):
        rows=bars()
        for index,row in enumerate(rows):row['close']=str(112-index)
        self.assertEqual(propose(symbol='BTCUSDT',entry_ms=T,as_of_ms=T,closed_hourly_bars=rows)['side'],'long')

    def test_research_proposal_cannot_be_a_v4_signal_plan(self):
        from research_lab.cpc_successor_v1.signal_plan_v2 import validate_signal_plan
        result=propose(symbol='BTCUSDT',entry_ms=T,as_of_ms=T,closed_hourly_bars=bars())
        self.assertIn('successor_plan_identity_invalid',validate_signal_plan(result))


if __name__=='__main__':unittest.main()
