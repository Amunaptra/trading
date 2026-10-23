import unittest
from tools.lagged_session_path_diagnostic_20261018 import paths,summarize,HOUR
from tools.screen_lagged_session_prices_20261017 import evaluate


class ExtensionTests(unittest.TestCase):
    def row(self,side='long'):
        return dict(symbol='BTCUSDT',entry_ms=HOUR,exit_ms=13*HOUR,entry_open='100',quality='OBSERVED',side=side,session='day',scenarios={})

    def bars(self):
        return [dict(symbol='BTCUSDT',open_time=i*HOUR,close_time=(i+1)*HOUR-1,high='110',low='80') for i in range(1,13)]

    def test_long(self):
        r=paths([self.row()],self.bars())[0]
        self.assertEqual((r['mfe'],r['mae'],r['bars']),('0.1','0.2',12))

    def test_short(self):
        r=paths([self.row('short')],self.bars())[0]
        self.assertEqual((r['mfe'],r['mae']),('0.2','0.1'))

    def test_no_exit_bar_or_order_invention(self):
        bars=self.bars()+[dict(symbol='BTCUSDT',open_time=13*HOUR,high='999',low='1')]
        r=paths([self.row()],bars)[0]
        self.assertEqual(r['mae'],'0.2');self.assertNotIn('first_hit',r)

    def test_missing_duplicate_nonfinite(self):
        for bars in (self.bars()[:-1],self.bars()+self.bars()[:1],[dict(b,high='NaN') for b in self.bars()]):
            self.assertEqual(paths([self.row()],bars)[0]['path_quality'],'UNKNOWN')

    def test_unknown_and_flat_not_dropped(self):
        rows=[dict(self.row(),scenarios=None),self.row('flat')]
        out=paths(rows,[])
        self.assertEqual(len(out),2);self.assertEqual(out[0]['path_quality'],'NOT_OBSERVED')
        self.assertEqual(summarize(out)['BTCUSDT:day']['observed'],1)

    def test_explicit_window_and_default_no_leak(self):
        before=evaluate([],[])
        new=evaluate([],[],lower=1777593600000,upper=1779235200000)
        self.assertEqual(len(new['rows']),76)
        self.assertEqual(sum(r['quality']=='OUTSIDE_DEVELOPMENT_WINDOW' for r in new['rows']),2)
        self.assertEqual(evaluate([],[]),before)
        with self.assertRaises(ValueError):evaluate([],[],lower=True,upper=0)


if __name__=='__main__':unittest.main()
