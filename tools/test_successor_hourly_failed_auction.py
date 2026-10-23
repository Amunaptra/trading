from dataclasses import replace
from decimal import Decimal as D
import unittest
from research_lab.cpc_successor_v1 import hourly_failed_auction_v1 as source

VALUES=[(105,106,104),(107,108,106),(109,110,108),(107,108,106),(105,106,104),
        (101,102,100),(103,104,102),(105,106,104),(107,108,106),(105,106,104),
        (104,105,103),(103,104,102),(104,105,103),(105,106,104)]


def bar(i,c=None,h=None,l=None,mirror=False):
    if c is None:c,h,l=VALUES[i]
    if mirror:c,h,l=210-c,210-l,210-h
    end=(i+1)*source.HOUR-1
    return dict(close_time=end,open_time=end-source.HOUR+1,open=c,high=h,low=l,close=c,closed=True)


def seed(mirror=False):
    kind=('HIGH','LOW','HIGH','LOW') if not mirror else ('LOW','HIGH','LOW','HIGH')
    prices=(110.,100.,108.,102.) if not mirror else (100.,110.,102.,108.)
    turns=tuple(source.Turn(k,p,(i+1)*source.HOUR-1,(i+3)*source.HOUR-1)
                for k,p,i in zip(kind,prices,(2,5,8,11)))
    bars=[bar(i,mirror=mirror) for i in range(14)]
    return source.seed('TESTUSDT',turns,bars,as_of_ms=bars[-1]['close_time'])


class AuctionTests(unittest.TestCase):
    def feed(self,state,b):return source.advance(state,b,as_of_ms=b['close_time'])

    def test_opposite_return_not_continuation_2R(self):
        state=seed();escape=self.feed(state,bar(14,112,114,111))
        self.assertIsNone(escape.observation)
        result=self.feed(escape.state,bar(15,109,113,107));p=result.observation
        self.assertEqual((p['side'],p['entry_reference'],p['stop_price'],p['target_price']),('short','109.0','114.0','105.0'))
        self.assertEqual(D(p['gross_target_r']),D('.8'))
        self.assertEqual(p['source_timeframe'],'1h');self.assertFalse(p['executable'])

    def test_mirror_down_escape_long_return(self):
        state=seed(True);state=self.feed(state,bar(14,112,114,111,mirror=True)).state
        p=self.feed(state,bar(15,109,113,107,mirror=True)).observation
        self.assertEqual((p['side'],p['entry_reference'],p['stop_price'],p['target_price']),('long','101.0','96.0','105.0'))

    def test_return_bar_extreme_is_known_before_observation(self):
        state=self.feed(seed(),bar(14,112,114,111)).state
        p=self.feed(state,bar(15,109,116,108)).observation
        self.assertEqual(p['stop_price'],'116.0')
        self.assertEqual(p['source_returned_at'],bar(15,109,116,108)['close_time'])

    def test_duplicate_return_cannot_emit_second_observation(self):
        state=self.feed(seed(),bar(14,112,114,111)).state
        state=self.feed(state,bar(15,109,113,107)).state
        self.assertIsNone(self.feed(state,bar(15,109,113,107)).observation)

    def test_terminal_attempt_not_resurrected(self):
        state=self.feed(seed(),bar(14,112,114,111)).state
        state=self.feed(state,bar(15,109,113,107)).state
        state=self.feed(state,bar(16,112,114,111)).state
        self.assertIsNone(self.feed(state,bar(17,109,113,107)).observation)

    def test_center_passed_is_no_entry_not_fake_profit(self):
        state=self.feed(seed(),bar(14,112,114,111)).state
        result=self.feed(state,bar(15,104,113,103))
        self.assertIsNone(result.observation)
        self.assertEqual(result.state.phase,'CENTER_ALREADY_PASSED_NO_ENTRY')

    def test_whole_range_overshot_is_not_late_inside_entry(self):
        state=self.feed(seed(),bar(14,112,114,111)).state
        result=self.feed(state,bar(15,99,113,98))
        self.assertEqual(result.state.phase,'PASSED_RANGE_WITHOUT_INSIDE_RETURN_NO_ENTRY')
        self.assertIsNone(self.feed(result.state,bar(16,109,110,99)).observation)

    def test_source_never_relabelled_5m(self):
        state=seed();bad=bar(14,112,114,111);bad['open_time']=bad['close_time']-299999
        with self.assertRaises(ValueError):self.feed(state,bad)

    def test_gap_and_conflict_rejected(self):
        state=self.feed(seed(),bar(14,112,114,111)).state
        with self.assertRaises(ValueError):self.feed(state,bar(16,109,110,108))
        with self.assertRaises(ValueError):self.feed(state,bar(14,112.5,114,111))

    def test_future_or_unclosed_bar_rejected(self):
        state=seed();b=bar(14,112,114,111)
        with self.assertRaises(ValueError):source.advance(state,b,as_of_ms=b['close_time']-1)
        b['closed']=False
        with self.assertRaises(ValueError):self.feed(state,b)

    def test_fake_or_future_confirmation_cannot_seed(self):
        state=seed();turns=list(state.turns);turns[-1]=replace(turns[-1],confirmed_at=turns[-1].confirmed_at+source.HOUR)
        with self.assertRaises(ValueError):source.seed('TESTUSDT',turns,[bar(i) for i in range(14)],as_of_ms=bar(13)['close_time'])

    def test_forming_closed_breach_not_retroactively_erased(self):
        state=seed();bars=[bar(i) for i in range(14)]
        # Unconfirmed newer high can have closed outside BEFORE the last-low
        # confirmation, without changing the four already-confirmed turns.
        bars[12]=bar(12,111,112,103)
        with self.assertRaisesRegex(ValueError,'forming_range_already_closed_breached'):
            source.seed('TESTUSDT',state.turns,bars,as_of_ms=bar(13)['close_time'])

    def test_receipt_time_cannot_create_new_observation_identity(self):
        state=self.feed(seed(),bar(14,112,114,111)).state;b=bar(15,109,113,107)
        first=source.advance(state,b,as_of_ms=b['close_time']).observation
        later=source.advance(state,b,as_of_ms=b['close_time']+1000).observation
        self.assertEqual(first['observation_id'],later['observation_id'])
        self.assertNotEqual(first['price_evidence_id'],later['price_evidence_id'])

    def test_regime_and_old_stop_metadata_cannot_change_source(self):
        state=self.feed(seed(),bar(14,112,114,111)).state;b=bar(15,109,113,107)
        decorated=dict(b,regime='changed',stop_price=1,target_price=1000,decision_time=999999999)
        self.assertEqual(self.feed(state,b),self.feed(state,decorated))

    def test_equal_outer_bounds_are_explicit_balanced_case(self):
        original=seed();turns=list(original.turns)
        turns[2]=replace(turns[2],price=110.0);turns[3]=replace(turns[3],price=100.0)
        bars=[bar(i) for i in range(14)];bars[8]=bar(8,107,110,106);bars[11]=bar(11,103,104,100)
        balanced=source.seed('TESTUSDT',turns,bars,as_of_ms=bars[-1]['close_time'])
        self.assertEqual((balanced.lower,balanced.upper,balanced.center),(100.0,110.0,'105.0'))


if __name__=='__main__':unittest.main()
