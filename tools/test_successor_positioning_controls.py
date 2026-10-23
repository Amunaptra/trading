from copy import deepcopy
import unittest
from tools.analyze_successor_positioning_controls import join,summarize


def fixture():
    obs=[dict(symbol='X',period_end_ms=t,received_at_ms=t+1,sum_open_interest='100',sum_open_interest_value='1000') for t in range(1800000,3600001,300000)]
    c=dict(candidate_id='a',symbol='X',side='long',close_time=3599999,versions=dict(p='v1'),structural='ENTRY_WINDOW_OBSERVED',market='NO_JOIN_OBSERVED',
        original_geometry=dict(as_of_ms=3600001,signal_close_time=3599999),
        path=dict(quality='COMPLETE_CLOSED_PUBLIC_PATH',bars=24,end=10799999,signed_fraction='0.01'))
    return c,{'X':obs}


class PositioningControlTests(unittest.TestCase):
    def test_all_controls_waiting_and_unknown_retained(self):
        c,o=fixture();wait=deepcopy(c);wait.update(candidate_id='b',symbol='Y',structural='WAIT_GEOMETRY')
        r=join([c,wait],o)
        self.assertEqual(len(r['rows']),2)
        self.assertEqual(r['rows'][1]['oi_sign'],'UNKNOWN')
        self.assertIsNone(r['rows'][0]['oi']['hourly_receipt_cutoff_ms'])

    def test_identity_versions_and_price_horizon(self):
        c,o=fixture()
        with self.assertRaisesRegex(ValueError,'duplicate'):join([c,c],o)
        d=deepcopy(c);d['versions']={'p':'v2'}
        self.assertEqual(len(join([c,d],o)['rows']),2)
        d=deepcopy(c);d['path']['end']+=1
        with self.assertRaisesRegex(ValueError,'horizon'):join([d],o)

    def test_future_receipts_cannot_be_oi_measurement(self):
        c,o=fixture()
        for b in o['X']:b['received_at_ms']=5000000
        r=join([c],o)
        self.assertEqual(r['rows'][0]['oi']['state'],'NO_CAUSAL_OI_RECEIPT')

    def test_within_cell_not_global_market_co_movement(self):
        rows=[]
        for clock,baseline in ((1,10.),(2,-10.)):
            for i in (0,1):
                rows.append(dict(side='long',structural='ENTRY_WINDOW_OBSERVED',oi_sign='BUILDUP',close_time=clock,versions={'p':'v'},
                    oi=dict(state='MEASURED',oi_quantity_change_30m=str(i+baseline)),
                    price_path=dict(quality='COMPLETE_CLOSED_PUBLIC_PATH',signed_fraction=str(i-baseline))))
        r=summarize(rows);long=next(x for x in r['within_cell_correlation'] if x['side']=='long')
        self.assertAlmostEqual(long['within_cell_pearson'],1.)
        self.assertIsNone(next(x for x in r['within_cell_correlation'] if x['side']=='short')['within_cell_pearson'])
