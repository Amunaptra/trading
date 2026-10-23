from copy import deepcopy
import unittest
from tools import test_successor_resume_pairs as fixtures
from tools.analyze_successor_local_resume import find_local_resume,KINDS
lifecycle=fixtures.lifecycle


class LocalResumeTests(unittest.TestCase):
    def fixture(self,side='long'):
        return fixtures.ResumePairTests().fixture(side)

    def test_local_confirmation_before_old_peak_both_sides(self):
        for side in ('long','short'):
            event,history=self.fixture(side)
            # Confirmation clears correction candle, but not original 103 / 97 peak.
            history[1].update(high=102.9 if side=='long' else 98.8,
                low=101.2 if side=='long' else 97.1,close=102.8 if side=='long' else 97.2)
            result=find_local_resume(event,history,lifecycle)
            self.assertEqual(result['state'],KINDS[0]);self.assertEqual(result['delay_minutes'],10)
            self.assertEqual(result['confirmation_level_clock'],history[0]['close_time'])

    def test_separate_retreat_required(self):
        event,history=self.fixture();history[0].update(high=104,close=103.5)
        history[1].update(high=105,close=104.5)
        self.assertEqual(find_local_resume(event,history[:2],lifecycle)['state'],'SOURCE_RIGHT_CENSORED')

    def test_failure_permanent(self):
        event,history=self.fixture();history[0].update(low=100,close=100)
        self.assertEqual(find_local_resume(event,history,lifecycle)['state'],'CLOSED_FAILURE_BEFORE_RESUME')

    def test_full_correction_extreme_and_immutable_first(self):
        event,history=self.fixture();history[0]['low']=100.8
        before=deepcopy((event,history));result=find_local_resume(event,history,lifecycle)
        self.assertEqual(float(result['correction_stop']),100.8)
        self.assertEqual((event,history),before)
        history[-1].update(high=1000,close=999)
        self.assertEqual(find_local_resume(event,history,lifecycle),result)

    def test_gap_and_foreign_source(self):
        event,history=self.fixture()
        self.assertEqual(find_local_resume(event,history[1:],lifecycle)['state'],'SOURCE_RIGHT_CENSORED')
        history[0]['symbol']='Y'
        with self.assertRaisesRegex(ValueError,'visibility'):find_local_resume(event,history,lifecycle)

    def test_directional_body_and_no_level_contact(self):
        event,history=self.fixture();history[0]['low']=101.2
        self.assertEqual(find_local_resume(event,history,lifecycle)['state'],KINDS[1])
        history[1].update(open=104)
        self.assertEqual(find_local_resume(event,history[:2],lifecycle)['state'],'SOURCE_RIGHT_CENSORED')


if __name__=='__main__':unittest.main()
