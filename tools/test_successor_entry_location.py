import unittest
from copy import deepcopy
from tools.analyze_successor_entry_location import location, analyze


def owner(side='long'):
    return dict(identity='owner', side=side, first_cross=30, failed_at=None,
                origin=dict(price=100 if side=='long' else 110, confirmed_at=20),
                boundary=dict(price=110 if side=='long' else 100, confirmed_at=10))


class LocationTests(unittest.TestCase):
    def test_mirror_and_age_zero_not_origin_price(self):
        a=location(owner(), 112, 30);b=location(owner('short'), 98, 30)
        self.assertEqual(a['consumed_fraction'], '1.2')
        self.assertEqual(a['consumed_fraction'], b['consumed_fraction'])

    def test_missing_owner_not_zero(self):
        self.assertIsNone(location(None, 112, 30)['consumed_fraction'])

    def test_failed_owner_not_active(self):
        p=owner();p['failed_at']=25
        self.assertEqual(location(p, 105, 30)['status'], 'FAILED_OWNER')

    def test_negative_fraction_not_clamped(self):
        self.assertEqual(location(owner(), 95, 30)['consumed_fraction'], '-0.5')

    def test_future_birth_confirmation_failure_rejected(self):
        for kind in ('birth', 'confirmation', 'failure'):
            p=owner()
            if kind=='birth':p['first_cross']=31
            elif kind=='failure':p['failed_at']=31
            else:p['origin']['confirmed_at']=31
            with self.assertRaises(ValueError):location(p, 112, 30)

    def test_invalid_geometry_and_nonfinite(self):
        p=owner();p['boundary']['price']=99
        with self.assertRaises(ValueError):location(p, 112, 30)
        for price in ('NaN', 'Infinity', 0):
            with self.assertRaises(ValueError):location(owner(), price, 30)

    def test_metadata_cannot_change_location(self):
        p=owner();q=deepcopy(p);q.update(stop=1, target=999, leverage=20, outcome='tp1')
        self.assertEqual(location(p, 112, 30), location(q, 112, 30))

    def test_cohorts_remain_separate_and_unknown_preserved(self):
        original=dict(candidate='a',symbol='X',side='long',outcome='stop',net='-1',cohort=None,
                      pattern=dict(signal_close_time=30,signal_reference=112))
        measured=dict(original,hierarchy=dict(parent=dict(observed_at=30,leg=owner()),child=None))
        other=dict(original,candidate='b');other_measured=dict(measured,candidate='b')
        unknown=dict(original,candidate='c')
        h=dict(cohorts=[dict(rows=[measured],unknown=[dict(candidate='c',reason='gap')]),
                        dict(rows=[other_measured],unknown=[])])
        r=analyze(h,[dict(rows=[original,unknown]),dict(rows=[other])])
        self.assertEqual((r['denominator'],r['measured'],len(r['unknown'])),(3,2,1))
        self.assertEqual(len(r['groups']),4)
        self.assertEqual({g['source_dataset'] for g in r['groups']}, {'FROZEN_SOURCE_1','FROZEN_SOURCE_2'})
        with self.assertRaises(ValueError):analyze(h,[dict(rows=[original,unknown,other,other])])


if __name__=='__main__':unittest.main()
