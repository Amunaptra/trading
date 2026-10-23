import unittest
from tools.analyze_successor_observed_exposure import analyze

def trade(cid,start,end,side='long',net='-1',symbol='TEST'):
    return dict(candidate=cid,opened_at='2026-10-01T00:'+start+':00Z',
        closed_at='2026-10-01T00:'+end+':00Z',side=side,net=net,gross=net,
        commission='0',other_net_adjustment='0',initial_risk='2',actual_entry_notional='100',
        outcome='stop' if net[0]=='-' else 'tp1',symbol=symbol)

class ExposureTests(unittest.TestCase):
    def test_half_open_lifetime_and_no_same_time_close_entry_overlap(self):
        r=analyze([trade('a','01','02'),trade('b','02','03')])
        self.assertEqual(r['peak_observed_open_count'],1)
        self.assertEqual(len(r['episodes']),2)
        self.assertTrue(all(x['overlapping_peer_count']==0 for x in r['entries']))

    def test_simultaneous_entries_not_arbitrary_serial_order(self):
        r=analyze([trade('a','01','03'),trade('b','01','02','short')])
        self.assertEqual(r['peak_observed_open_count'],2)
        self.assertTrue(all(x['signed_observed_notional']=='0' for x in r['entries']))
        self.assertEqual(r['peak_observed_initial_stop_risk'],'4')
        self.assertTrue(all(x['same_side_peer_count']==0 for x in r['entries']))

    def test_later_overlap_not_classified_as_lifetime_isolated(self):
        r=analyze([trade('a','01','03'),trade('b','02','04')])
        self.assertEqual(r['entries'][0]['observed_open_count'],1)
        self.assertEqual(r['entries'][0]['overlapping_peer_count'],1)
        self.assertEqual(len(r['episodes']),1)

    def test_realized_drawdown_ties_aggregate_and_net_identity(self):
        rows=[trade('a','01','02',net='2'),trade('b','02','03',net='-3'),trade('c','02','03',net='2')]
        r=analyze(rows)
        self.assertEqual(r['realized_cash_drawdown'],'1')
        self.assertEqual(r['total']['net'],'1')
        self.assertEqual(r,analyze(list(reversed(rows))))

    def test_duplicate_clock_and_financial_errors_fail(self):
        for rows in ([trade('a','01','02'),trade('a','03','04')],[trade('a','02','01')]):
            with self.assertRaises(ValueError):analyze(rows)
        row=trade('a','01','02');row['commission']='1'
        with self.assertRaisesRegex(ValueError,'net_identity'):analyze([row])

if __name__=='__main__':unittest.main()
