from decimal import Decimal as D
import unittest
from tools.screen_lagged_session_prices_20261017 import evaluate,HOUR,LOWER

T=LOWER+8*HOUR


def fixture():
    prior=[dict(symbol='BTCUSDT',open_time=T-25*HOUR+i*HOUR,close_time=T-24*HOUR-1+i*HOUR,
                open=str(100+i),high=str(100+i),low=str(100+i),close=str(100+i)) for i in range(13)]
    held=[dict(symbol='BTCUSDT',open_time=T+i*HOUR,close_time=T+(i+1)*HOUR-1,
               open='100' if i<12 else '90',high='100' if i<12 else '90',
               low='100' if i<12 else '90',close='100' if i<12 else '90') for i in range(13)]
    rates=[dict(symbol='BTCUSDT',timestamp=t,funding_rate='.001') for t in (T-1,T+HOUR,T+12*HOUR+1)]
    return prior+held,rates


def target(result):return next(r for r in result['rows'] if r['symbol']=='BTCUSDT' and r['entry_ms']==T)


class SessionPriceScreenTests(unittest.TestCase):
    def test_linear_short_quantity_cash_and_exit_notional_fee(self):
        row=target(evaluate(*fixture()))
        self.assertEqual(row['side'],'short')
        values=row['scenarios']['5']
        self.assertEqual(D(values['price']),D('.1'))
        self.assertEqual(D(values['friction']),D('.00095'))
        self.assertEqual(D(values['net_lower']),D('.10005'))

    def test_missing_interval_remains_unknown_not_next_open(self):
        hourly,rates=fixture();hourly=[r for r in hourly if r['open_time']!=T+4*HOUR]
        row=target(evaluate(hourly,rates))
        self.assertEqual(row['quality'],'UNKNOWN');self.assertIsNone(row['scenarios'])

    def test_boundary_payment_uses_cash_bounds_not_favorable_ownership(self):
        hourly,rates=fixture();rates.append(dict(symbol='BTCUSDT',timestamp=T,funding_rate='.002'))
        values=target(evaluate(hourly,rates))['scenarios']['5']
        self.assertEqual(D(values['funding_lower']),D('.001'))
        self.assertEqual(D(values['funding_upper']),D('.003'))

    def test_missing_funding_not_assumed_zero(self):
        hourly,_=fixture();row=target(evaluate(hourly,[]))
        self.assertEqual(row['reason'],'FUNDING_WINDOW_NOT_BRACKETED')
        self.assertIsNone(row['scenarios'])

    def test_constant_flat_is_not_missing_or_fee_charged(self):
        hourly,rates=fixture()
        for row in hourly:
            if row['open_time']<T:
                for field in ('open','high','low','close'):row[field]='100'
        row=target(evaluate(hourly,rates))
        self.assertEqual(row['quality'],'FLAT_OBSERVED')
        self.assertEqual(row['scenarios']['20']['net_lower'],'0')

    def test_all_prescribed_clocks_preserved_including_unknowns(self):
        result=evaluate(*fixture())
        self.assertEqual(len(result['rows']),244)
        for asset in result['assets'].values():self.assertEqual(asset['scheduled_intervals'],122)
        self.assertFalse(result['promotion_eligible'])

    def test_official_metadata_migration_cannot_change_rows_or_cash(self):
        from tools.seal_lagged_session_official_v2_20261017 import seal
        result=evaluate(*fixture());result.update(authoritative_archives_verified=14,official_archive_inputs=True,
                                                conditional_old_cache_not_exact_paper_replay=True)
        revised=seal(result,dict(state='COMPLETE',files=[{}]*14))
        self.assertEqual(revised['rows'],result['rows']);self.assertEqual(revised['assets'],result['assets'])
        self.assertFalse(revised['conditional_old_cache_not_exact_paper_replay'])
        self.assertFalse(revised['promotion_eligible'])

    def test_incomplete_archive_set_cannot_claim_official_metadata(self):
        from tools.seal_lagged_session_official_v2_20261017 import seal
        with self.assertRaisesRegex(ValueError,'complete_official_manifest'):
            seal({},dict(state='FAILED',files=[]))


if __name__=='__main__':unittest.main()
