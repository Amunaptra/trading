import copy
from fractions import Fraction as F
import unittest
from tools.analyze_successor_peer_direction_information import Core,peer_directions,probabilities,summarize

SYMBOLS=('AUSDT','BUSDT','CUSDT')


def frame(i,closes=(100,100,100),delay=10):
    end=(i+1)*300000-1
    return {s:dict(symbol=s,close_time=end,open_time=end-299999,open=c,high=c,low=c,close=c,
        closed=True,received_at_ms=end+delay,market_environment='binance_usdm_public')
        for s,c in zip(SYMBOLS,closes)}


def run(frames):
    core=Core(SYMBOLS)
    for row in frames:core.consume(row)
    return core


class InformationTests(unittest.TestCase):
    def test_leave_one_out_odd_and_even_peer_sets(self):
        for values in ((F(1,2),F(2),F(4)),(F(1,2),F(1),F(2),F(4)),
                       (F(1,2),F(1),F(1),F(2),F(4))):
            ratios={str(i):v for i,v in enumerate(values)};got=peer_directions(ratios)
            for s in ratios:
                other=sorted(v for k,v in ratios.items() if k!=s);n=len(other)
                x=other[n//2]-1 if n%2 else other[n//2-1]*other[n//2]-1
                self.assertEqual(got[s],(x>0)-(x<0))

    def test_own_value_excluded_from_own_market_feature(self):
        first={'A':F(1),'B':F(1,2),'C':F(2)}
        second=dict(first,A=F(1000))
        self.assertEqual(peer_directions(first)['A'],peer_directions(second)['A'])

    def test_zero_direction_is_valid_not_missing(self):
        core=run([frame(i) for i in range(6)]);summary=summarize(core.records)
        self.assertEqual(summary['class_counts'],{'0':9})
        self.assertEqual(summary['known_targets'],9)

    def test_right_censor_and_warmup_retained(self):
        core=run([frame(i) for i in range(6)]);summary=summarize(core.records)
        self.assertEqual(summary['source_rows'],18)
        self.assertEqual(summary['status_counts']['WARMUP_PRICE_HISTORY'],6)
        self.assertEqual(summary['status_counts']['RIGHT_CENSORED_NEXT_DIRECTION'],3)

    def test_flat_peer_addition_has_same_probabilities(self):
        core=run([frame(i) for i in range(6)])
        for row in core.records:
            if row[6] is not None:self.assertEqual(row[6],row[7])

    def test_symbol_order_does_not_change_simultaneous_learning(self):
        frames=[frame(i,(100+i,100-i,100+2*i)) for i in range(7)]
        shuffled=[dict(reversed(list(f.items()))) for f in frames]
        self.assertEqual(run(frames).records,run(shuffled).records)

    def test_future_target_changes_not_current_forecast(self):
        frames=[frame(i,(100+i,100+2*i,100-i)) for i in range(7)]
        altered=copy.deepcopy(frames);altered[4]=frame(4,(80,90,110))
        a=run(frames);b=run(altered)
        at=frame(3)['AUSDT']['close_time']
        self.assertEqual([r[:8] for r in a.records if r[1]==at],
                         [r[:8] for r in b.records if r[1]==at])

    def test_counts_are_copied_not_mutated_after_label(self):
        core=run([frame(i) for i in range(3)])
        prior=[r for r in core.records if r[6] is not None]
        counts=copy.deepcopy([r[6:8] for r in prior])
        for i in range(3,7):core.consume(frame(i))
        self.assertEqual([r[6:8] for r in prior],counts)

    def test_previsible_next_clock_is_unknown_not_zero(self):
        frames=[frame(0),frame(1),frame(2,delay=400000),frame(3,delay=100001)]
        core=run(frames);unknown=[r for r in core.records if r[10]=='PRE_VISIBLE_TARGET_CLOCK_UNKNOWN']
        self.assertEqual(len(unknown),3)
        self.assertTrue(all(r[8] is None for r in unknown))
        self.assertTrue(all(sum(r[6])==0 for r in core.pending.values()))

    def test_missing_member_rejected(self):
        bad=frame(0);bad.pop('AUSDT')
        with self.assertRaises(ValueError):Core(SYMBOLS).consume(bad)

    def test_gap_and_conflicting_same_clock_rejected(self):
        core=run([frame(0)])
        with self.assertRaises(ValueError):core.consume(frame(2))
        with self.assertRaises(ValueError):core.consume(frame(0,(99,100,100)))

    def test_receipt_future_and_unclosed_rejected(self):
        bad=frame(0);bad['AUSDT']['received_at_ms']=bad['AUSDT']['close_time']
        with self.assertRaises(ValueError):Core(SYMBOLS).consume(bad)
        bad=frame(0);bad['AUSDT']['closed']=False
        with self.assertRaises(ValueError):Core(SYMBOLS).consume(bad)

    def test_probabilities_exact_sum_and_positive(self):
        for counts in ((0,0,0),(1,2,3),(20,0,0)):
            p=probabilities(counts)
            self.assertEqual(sum(p),1);self.assertTrue(all(v>0 for v in p))

    def test_cold_restart_from_same_frozen_input_is_exact(self):
        frames=[frame(i,(100+i,100-i,100+2*i)) for i in range(7)]
        self.assertEqual(run(frames).records,run(copy.deepcopy(frames)).records)


if __name__=='__main__':unittest.main()
