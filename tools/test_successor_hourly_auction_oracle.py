import unittest
from dataclasses import asdict
from tools.verify_successor_hourly_auction_discovery import reference,minute_path_oracle
from tools.analyze_successor_hourly_auction_cohort import collect
from tools.test_successor_hourly_failed_auction import bar
from tools.test_successor_hourly_auction_paths import plan,minute
from tools.analyze_successor_hourly_auction_cohort import evaluate


class OracleTests(unittest.TestCase):
    def compare(self,bars):
        actual=collect('TESTUSDT',bars);oracle=reference('TESTUSDT',bars)
        for field in ('records','observations','event_counts'):
            self.assertEqual(oracle[field],actual[field])

    def test_short_full_records(self):
        self.compare([bar(i) for i in range(14)]+[bar(14,112,114,111),bar(15,109,113,107)])

    def test_long_full_records(self):
        self.compare([bar(i,mirror=True) for i in range(14)]+[bar(14,112,114,111,True),bar(15,109,113,107,True)])

    def test_pending_after_three_hundred_hour_flat(self):
        self.compare([bar(i) for i in range(14)]+[bar(i,105,106,104) for i in range(14,320)])

    def test_no_entry_center_passed(self):
        self.compare([bar(i) for i in range(14)]+[bar(14,112,114,111),bar(15,104,113,103)])

    def test_ambiguous_new_turn_and_forming_breach(self):
        bars=[bar(i) for i in range(14)];bars[12]=bar(12,111,112,103)
        self.compare(bars)
        bars=[bar(i) for i in range(14)];bars[8]=bar(8,105,120,90)
        self.compare(bars)

    def test_independent_minute_paths_all_outcomes(self):
        p=plan()
        for stream in ([minute(p,0)], [minute(p,0),minute(p,1,h=115,l=108)],
            [minute(p,0),minute(p,1,h=110,l=104)], [minute(p,0),minute(p,1,h=115,l=104)],
            [minute(p,0),minute(p,1,o=115,h=116,l=114)],
            [minute(p,i,c=108) for i in range(1441)]):
            expected,_=evaluate([p],stream);actual={}
            self.assertEqual(list(minute_path_oracle([p],iter(stream),actual)),stream)
            self.assertEqual(actual,expected)


if __name__=='__main__':unittest.main()
