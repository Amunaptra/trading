import unittest
from tools.analyze_successor_entry_breadth import measure,price,FIVE


class BreadthTests(unittest.TestCase):
    def fixture(self):
        end=13*FIVE-1
        row=dict(candidate='c',symbol='A',side='long',pattern=dict(signal_close_time=end,as_of_ms=end+1),outcome='stop')
        data={}
        for s,v in [('A',110),('B',120),('C',100)]:
            data[s]={t:[dict(close=str(v if t==end else 100),received_at_ms=t+1)] for t in (end,end-FIVE,end-3*FIVE,end-12*FIVE)}
        return row,data

    def test_known_returns_and_peers(self):
        r,d=self.fixture();w=measure(r,d)['windows'][0]
        self.assertEqual(w['matched_symbols'],3);self.assertEqual(w['positive'],2)
        self.assertEqual(float(w['median_return_pct']),10)
        self.assertEqual(float(w['directional_peer_percentile']),.5)

    def test_future_revision_cannot_change_feature(self):
        r,d=self.fixture();before=measure(r,d)
        d['A'][r['pattern']['signal_close_time']].append(dict(close='1',received_at_ms=r['pattern']['as_of_ms']+1))
        d['FUTURE']={r['pattern']['signal_close_time']:[dict(close='3',received_at_ms=r['pattern']['as_of_ms']+1)]}
        self.assertEqual(before,measure(r,d))

    def test_conflict_is_unknown_not_zero(self):
        value,reason=price([dict(close='1',received_at_ms=1),dict(close='2',received_at_ms=1)],2)
        self.assertIsNone(value);self.assertEqual(reason,'CONFLICTING_CAUSAL_CLOSE')

    def test_missing_excluded_and_counted(self):
        r,d=self.fixture();d['B'].pop(r['pattern']['signal_close_time'])
        w=measure(r,d)['windows'][0];self.assertEqual(w['matched_symbols'],2)
        self.assertEqual(w['excluded'],{'MISSING_CAUSAL_RECEIPT':1})

    def test_outcome_independence_and_side_mirror(self):
        r,d=self.fixture();before=measure(r,d);r['outcome']='tp1'
        self.assertEqual(before,measure(r,d));r['side']='short'
        self.assertEqual(float(measure(r,d)['windows'][0]['directional_own_return_pct']),-10)

    def test_previous_close_does_not_use_signal_prices(self):
        r,d=self.fixture();before=measure(r,d,5)
        d['A'][r['pattern']['signal_close_time']][0]['close']='1000'
        self.assertEqual(before,measure(r,d,5))
        self.assertEqual(before['measurement_end'],r['pattern']['signal_close_time']-FIVE)


if __name__=='__main__':unittest.main()
