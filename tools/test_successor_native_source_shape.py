import unittest
from decimal import Decimal
from copy import deepcopy
from tools.analyze_successor_native_source_shape import measure,analyze


def fixture(side='long'):
    bars=[]
    for n in range(13):
        op=100 if n<12 else 101;cl=100 if n<12 else 102
        hi=101 if n<12 else 103;lo=99 if n<12 else 100
        if side=='short':op,cl,hi,lo=200-op,200-cl,200-lo,200-hi
        bars.append(dict(open=op,close=cl,high=hi,low=lo,close_time=(n+1)*300000-1,
                         received_at_ms=(n+1)*300000))
    return dict(candidate='a',symbol='X',side=side,outcome='stop',net='-1',cohort=None,
                causal_pre_bars=bars,conflicting_close_times=[],pattern=dict(decision_time=3599999,
                signal_close_time=3899999,as_of_ms=3900000,signal_reference=102 if side=='long' else 98,
                frozen_breakout_level=101 if side=='long' else 99,stop_price=99 if side=='long' else 101,
                route='CLOSED_5M_BREAKOUT',first_breakout_close_time=3899999,entry_extension_r=1/3))


class ShapeTests(unittest.TestCase):
    def test_mirror_features(self):
        numeric=lambda r:{k:Decimal(v) if v is not None else None for k,v in r['features'].items()}
        self.assertEqual(numeric(measure(fixture(),12)),numeric(measure(fixture('short'),12)))

    def test_zero_path_undefined_not_zero_or_bullish(self):
        r=measure(fixture(),12)
        self.assertIsNone(r['features']['base_path_efficiency'])
        self.assertIn('base_path_efficiency',r['undefined_fields'])

    def test_no_volume_imputation(self):
        r=fixture();self.assertEqual(measure(r,12)['volume_status'],'NOT_CAPTURED')
        for bar in r['causal_pre_bars']:bar['volume']=0
        self.assertEqual(measure(r,12)['volume_status'],'CAPTURED_NOT_ANALYZED')
        self.assertEqual(measure(r,12)['features'],measure(fixture(),12)['features'])

    def test_outcomes_and_postpath_cannot_change_features(self):
        r=fixture();a=measure(r,12);r.update(outcome='tp1',net='100',post_entry_bars=[dict(close=999)])
        self.assertEqual(a['features'],measure(r,12)['features'])

    def test_future_receipt_conflict_gap_are_unknown(self):
        for mutation in ('future','conflict','gap'):
            r=fixture()
            if mutation=='future':r['causal_pre_bars'][0]['received_at_ms']=3900001
            elif mutation=='conflict':r['conflicting_close_times']=[299999]
            else:del r['causal_pre_bars'][0]
            out=analyze([dict(rows=[r])],12)
            self.assertEqual(out['measured'],0);self.assertEqual(len(out['unknown']),1)

    def test_native_price_and_level_must_match(self):
        for key in ('signal_reference','frozen_breakout_level'):
            r=fixture();r['pattern'][key]+=1
            with self.assertRaises(ValueError):measure(r,12)

    def test_source_datasets_and_missing_candidates_retained(self):
        a=fixture();b=deepcopy(a);b['candidate']='b';b['conflicting_close_times']=[299999]
        out=analyze([dict(rows=[a]),dict(rows=[b])],12)
        self.assertEqual((out['denominator'],out['measured']),(2,1))
        self.assertEqual(out['unknown'][0]['source_dataset'],2)
        with self.assertRaises(ValueError):analyze([dict(rows=[a,a])],12)

    def test_stop_r_and_range_are_separate_units(self):
        a=fixture();b=deepcopy(a);b['pattern']['stop_price']=98
        aa=measure(a,12)['features'];bb=measure(b,12)['features']
        self.assertEqual(aa['base_start_to_signal_fraction'],bb['base_start_to_signal_fraction'])
        self.assertNotEqual(aa['base_start_to_signal_r'],bb['base_start_to_signal_r'])

    def test_pairwise_overlap_ties_and_missing_cells(self):
        a=fixture();b=deepcopy(a);b.update(candidate='b',outcome='tp1')
        out=analyze([dict(rows=[a,b])],12)
        for c in out['comparisons']:
            if c['outcome']=='tp1' and c['feature']!='base_path_efficiency':
                self.assertEqual(Decimal(c['winner_greater_plus_half_ties']),Decimal('0.5'))
                self.assertEqual(c['comparison_pairs'],1)
            else:self.assertIsNone(c['winner_greater_plus_half_ties'])

    def test_flat_signal_range_is_undefined_not_favorable(self):
        r=fixture();r['causal_pre_bars'][-1].update(open=102,high=102,low=102,close=102)
        out=measure(r,12)
        self.assertEqual(out['directional_body_label'],'DOJI')
        self.assertIsNone(out['features']['signal_directional_body_fraction'])
        self.assertIsNone(out['features']['signal_directional_close_location'])


if __name__=='__main__':unittest.main()
