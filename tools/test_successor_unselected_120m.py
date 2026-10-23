import copy, unittest
from decimal import Decimal as D
from tools.analyze_successor_unselected_120m import path,summarize,FIVE,validate_archived_history


class FollowTest(unittest.TestCase):
    def fixture(self,side='long'):
        signal=102 if side=='long' else 98
        event=dict(event_id='E',entry_sha256='SEALED',entry=dict(symbol='X',features=None,
            signal_receipt=dict(close_time=FIVE-1,close=signal),
            entry_owner=dict(state=dict(active=dict(side=side,upper=dict(price=101),lower=dict(price=99))))))
        prices={('X',(i+1)*FIVE-1):dict(close_time=(i+1)*FIVE-1,open=signal,high=signal+1,low=signal-1,close=signal) for i in range(1,25)}
        return event,prices

    def test_symmetric_terminal_and_original_seal(self):
        for side,last in (('long',104),('short',96)):
            e,p=self.fixture(side);original=copy.deepcopy(e);p[('X',25*FIVE-1)].update(close=last,high=max(last,103),low=min(last,97))
            r=path(e,p,set());self.assertEqual(r['quality'],'COMPLETE_24_CLOSED_BARS')
            self.assertEqual(D(r['facts']['signed_terminal_width']),D(1));self.assertEqual(e,original)

    def test_missing_and_conflict_retained(self):
        e,p=self.fixture();del p[('X',2*FIVE-1)]
        r=path(e,p,set());self.assertIsNone(r['facts']);self.assertEqual(r['missing_close_times'],[2*FIVE-1])
        e,p=self.fixture();r=path(e,p,{('X',3*FIVE-1)});self.assertIsNone(r['facts'])

    def test_future_and_signal_partial_ignored(self):
        e,p=self.fixture();before=path(e,p,set())
        p[('X',26*FIVE-1)]=dict(close=-1000);p[('X',FIVE-1)]=dict(close=-1000)
        self.assertEqual(path(e,p,set()),before)

    def test_inside_touch_and_zero_excursion_floor(self):
        e,p=self.fixture();r=path(e,p,set());self.assertIsNone(r['facts']['first_closed_return_inside'])
        p[('X',2*FIVE-1)].update(close=101)
        self.assertEqual(path(e,p,set())['facts']['first_closed_return_inside'],2*FIVE-1)

    def test_group_denominators(self):
        e,p=self.fixture();a=path(e,p,set());b=path(e,{},set());g=summarize([a,b])
        allgroup=next(x for x in g if x['side']=='all');self.assertEqual(allgroup['denominator'],2);self.assertEqual(allgroup['complete'],1)

    def test_archived_receipt_not_fake_live(self):
        b=dict(receipt_origin='REST_BOOTSTRAP_OBSERVED_NOW_NOT_HISTORICAL_RECEIPT',
            schema_version='CPCSuccessorClosed5mReceiptV2',runtime_authority='NONE',execution_authority='NONE',
            open_time=0,close_time=FIVE-1,received_at_ms=5*FIVE,open=100,high=101,low=99,close=100)
        validate_archived_history(b,5*FIVE)
        b['receipt_origin']='LIVE_WS_CLOSED_EVENT'
        with self.assertRaises(ValueError):validate_archived_history(b,5*FIVE)
        b['receipt_origin']='REST_BOOTSTRAP_OBSERVED_NOW_NOT_HISTORICAL_RECEIPT'
        with self.assertRaises(ValueError):validate_archived_history(b,4*FIVE)

    def test_recovery_provenance_keeps_original_entry(self):
        e,p=self.fixture();p[('X',2*FIVE-1)]['followup_observation_basis']='ARCHIVED_REST_HISTORY'
        r=path(e,p,set());self.assertEqual(r['archived_history_close_times'],[2*FIVE-1]);self.assertEqual(r['entry_sha256'],'SEALED')


if __name__=='__main__':unittest.main()
