import unittest
from copy import deepcopy
from decimal import Decimal as D
from tools.test_successor_market_component import ComponentTests
from tools.analyze_successor_peer_component import interval,measure,summarize,FIVE

class PeerTests(unittest.TestCase):
    def fixture(self):
        r,o=ComponentTests().fixture();o['B']=deepcopy(o['BTCUSDT']);o['C']=deepcopy(o['BTCUSDT'])
        return r,o

    def test_own_excluded_and_membership_evidence(self):
        r,o=self.fixture();end=r['pattern']['signal_close_time']-FIVE
        before=interval(o,'A',end,r['pattern']['as_of_ms']);o['A'][end][0]['close']='1'
        self.assertEqual(before,interval(o,'A',end,r['pattern']['as_of_ms']))
        self.assertEqual(before['matched'],3);self.assertEqual(len(before['membership_sha256']),64)

    def test_fit_and_compound_exact(self):
        r,o=self.fixture();m=measure(r,o)
        self.assertEqual(D(m['beta']),1);self.assertEqual(m['fit_returns'],60)
        self.assertLess(m['fit_last'],r['pattern']['signal_close_time'])
        self.assertLess(abs(D(m['paths']['fixed120m']['descriptive_remainder_fraction'])),D('1e-25'))

    def test_future_receipt_cannot_change_fit(self):
        r,o=self.fixture();old=measure(r,o);t=r['pattern']['signal_close_time']-FIVE
        o['B'][t].append(dict(close='1',received_at_ms=r['pattern']['as_of_ms']+1))
        changed=measure(r,o)
        self.assertEqual(old['beta'],changed['beta']);self.assertEqual(old['fit_peer_intervals'],changed['fit_peer_intervals'])

    def test_missing_conflicting_peer_counted(self):
        r,o=self.fixture();t=r['pattern']['signal_close_time']-FIVE
        o['B'].pop(t);o['C'][t].append(dict(close='1',received_at_ms=t+1))
        p=interval(o,'A',t,r['pattern']['as_of_ms']);self.assertEqual(p['matched'],1)
        self.assertEqual(p['excluded'],{'MISSING_CAUSAL_RECEIPT':1,'CONFLICTING_CAUSAL_CLOSE':1})

    def test_all_missing_not_zero_market(self):
        r,o=self.fixture()
        with self.assertRaisesRegex(ValueError,'NO_MATCHED'):interval({'A':o['A']},'A',r['pattern']['signal_close_time'],r['pattern']['as_of_ms'])

    def test_signal_not_fit_and_side_symmetry(self):
        r,o=self.fixture();old=measure(r,o);r['side']='short';new=measure(r,o)
        self.assertEqual(D(old['paths']['fixed120m']['signed_own_fraction']),-D(new['paths']['fixed120m']['signed_own_fraction']))
        at=r['pattern']['signal_close_time'];o['A'][at][0]['close']='200';r['pattern']['signal_reference']='200'
        self.assertEqual(new['beta'],measure(r,o)['beta'])

    def test_unknown_group_denominator(self):
        g=summarize([dict(side='long',outcome='stop',quality='UNKNOWN')])[0]
        self.assertEqual(g['denominator'],1);self.assertEqual(g['complete'],0)

if __name__=='__main__':unittest.main()
