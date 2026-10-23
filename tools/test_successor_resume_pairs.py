from copy import deepcopy
from pathlib import Path
import os
import unittest
from tools.analyze_successor_resume_pairs import find_resume,resume_touch,load_stage,FIVE

lifecycle,_=load_stage(Path(os.environ.get('SUCCESSOR_RESUME_PAIR_STAGE',str(Path(__file__).resolve().parents[1]/'tmp/successor_setup_geometry'))))


class ResumePairTests(unittest.TestCase):
    def fixture(self,side='long'):
        at=3*FIVE-1
        def receipt(i,op,hi,lo,cl):return dict(symbol='X',timeframe='5m',market_environment='binance_usdm_public',
            closed=True,close_time=at+i*FIVE,open_time=at+(i-1)*FIVE+1,received_at_ms=at+i*FIVE+10,
            open=op,high=hi,low=lo,close=cl)
        signal=receipt(0,100,103,100,102)
        recent=[dict(close_time=at-2*FIVE,open=100,high=101,low=99,close=100),
            dict(close_time=at-FIVE,open=100,high=101,low=99,close=100),signal]
        event=dict(event_id='e',entry_sha256='h',entry=dict(symbol='X',features=None,signal_receipt=signal,
            entry_owner=dict(state=dict(active=dict(side=side,setup_id='s',formed_at=at-FIVE,first_cross=at,
                upper=dict(price=101),lower=dict(price=99)),recent=recent))))
        history=[receipt(1,102,102.5,101,101.5),receipt(2,101.5,104,101.2,103.5),
            receipt(3,103.5,104,103,103.5),receipt(4,103.5,109,103,108.6)]
        if side=='short':
            for b in recent+history:
                b.update(open=200-b['open'],high=200-b['low'],low=200-b['high'],close=200-b['close'])
        return event,history

    def test_closed_resume_both_sides_and_full_extreme(self):
        for side in ('long','short'):
            event,history=self.fixture(side);r=find_resume(event,history,lifecycle)
            self.assertEqual(r['state'],'CLOSED_RETEST_RESUME');self.assertEqual(r['delay_minutes'],10)
            self.assertEqual(r['setup_id'],'s');self.assertEqual(float(r['correction_stop']),101 if side=='long' else 99)
            self.assertEqual(resume_touch(event,r,history,15)['state'],'TARGET_FIRST')

    def test_failed_range_cannot_reappear(self):
        event,history=self.fixture();history[0].update(low=100,close=100)
        self.assertEqual(find_resume(event,history,lifecycle)['state'],'CLOSED_FAILURE_BEFORE_RESUME')

    def test_no_separate_retreat_no_resume(self):
        event,history=self.fixture();history[0].update(high=104,close=103.5);history[1].update(high=105,close=104.5)
        self.assertEqual(find_resume(event,history[:2],lifecycle)['state'],'SOURCE_RIGHT_CENSORED')

    def test_future_does_not_change_first_resume_or_inputs(self):
        event,history=self.fixture();before=deepcopy(event);r=find_resume(event,history,lifecycle)
        history[-1].update(high=1000,close=999)
        self.assertEqual(find_resume(event,history,lifecycle),r);self.assertEqual(event,before)

    def test_source_gap_unknown(self):
        event,history=self.fixture();history.pop(0)
        self.assertEqual(find_resume(event,history,lifecycle)['state'],'SOURCE_RIGHT_CENSORED')

    def test_pre_visibility_touch_ambiguous(self):
        event,history=self.fixture();r=find_resume(event,history,lifecycle);history[2]['high']=109
        self.assertEqual(resume_touch(event,r,history,15)['state'],'PRE_VISIBLE_BAR_AMBIGUOUS')


if __name__=='__main__':unittest.main()
