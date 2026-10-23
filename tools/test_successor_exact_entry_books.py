import copy,unittest
from tools.extract_successor_exact_entry_books import attach,book_features,sha


class BookTests(unittest.TestCase):
    def fixture(self):
        plan=dict(symbol='XUSDT',side='long',close_time=299999,prepared_at_ms=301000,join_evidence_id='j',
                  stop_price='9',target_price='12',estimated_public_cost_r='.1')
        market={k:dict(symbol='XUSDT',source_ref=k,observed_at_ms=300100) for k in ('quote','depth','commission')}
        market['depth'].update(market_environment='binance_usdm_public',bids=[['10','3']],asks=[['11','1']])
        cost=dict(symbol='XUSDT',side='long',as_of_ms=300500,source_refs={k:k for k in market},estimated_cost_r=.1)
        cost['evidence_id']=sha(cost)
        joined=dict(evidence_id='j',status='ENTRY_MARKET_WINDOW_OBSERVED',cost=cost,current_geometry=dict(stop_price=9,target_price=12))
        event=dict(result=dict(symbol='XUSDT',close_time=299999,completed_at_ms=301100,market=market,joins=dict(long=joined)))
        return plan,event

    def test_exact_identity_and_duplicate(self):
        p,e=self.fixture();r=attach(p,[e,copy.deepcopy(e)])
        self.assertEqual(r['matched_duplicate_records'],2)

    def test_wrong_join_is_not_selected(self):
        p,e=self.fixture();p['join_evidence_id']='other'
        with self.assertRaisesRegex(ValueError,'exact_join_missing'):attach(p,[e])

    def test_cost_hash_corruption(self):
        p,e=self.fixture();e['result']['joins']['long']['cost']['estimated_cost_r']=.2
        with self.assertRaisesRegex(ValueError,'cost_digest_invalid'):attach(p,[e])

    def test_future_book_rejected(self):
        p,e=self.fixture();e['result']['market']['depth']['observed_at_ms']=400000
        with self.assertRaisesRegex(ValueError,'market_source_clock_invalid'):attach(p,[e])

    def test_conflicting_record_rejected(self):
        p,e=self.fixture();f=copy.deepcopy(e);f['result']['completed_at_ms']+=1
        with self.assertRaisesRegex(ValueError,'exact_join_conflicting'):attach(p,[e,f])

    def test_mirrored_side_and_invalid_book(self):
        d=dict(bids=[['10','3']],asks=[['11','1']]);a=book_features(d,'long');b=book_features(d,'short')
        for k in ('directional_visible_level_imbalance','directional_10bps_imbalance','directional_microprice_position'):
            self.assertAlmostEqual(float(a[k]),-float(b[k]))
        d['asks']=[['9','1']]
        with self.assertRaisesRegex(ValueError,'book_crossed'):book_features(d,'long')


if __name__=='__main__':unittest.main()
