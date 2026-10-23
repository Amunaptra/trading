from copy import deepcopy
from pathlib import Path
import os
import unittest
from tools.audit_successor_native_local_confirmation import measure,history_index,FIVE
from tools.analyze_successor_resume_pairs import load_stage

lifecycle,_=load_stage(Path(os.environ.get('SUCCESSOR_RESUME_PAIR_STAGE',str(Path(__file__).resolve().parents[1]/'tmp/successor_setup_geometry'))))


class NativeJoinTests(unittest.TestCase):
    def fixture(self):
        def bar(i,op=100,hi=101,lo=99,cl=100):return dict(symbol='X',timeframe='5m',
            market_environment='binance_usdm_public',closed=True,open_time=i*FIVE,
            close_time=(i+1)*FIVE-1,received_at_ms=(i+1)*FIVE+10,
            source_ref=str(i),open=op,high=hi,low=lo,close=cl)
        pre=[bar(i) for i in range(12)]+[bar(12,100,103,100,102)]
        post=[bar(13,102,102.5,101.2,101.5),bar(14,101.5,102.9,101.2,102.8)]
        p=dict(decision_time=12*FIVE-1,signal_close_time=13*FIVE-1,
            first_breakout_close_time=13*FIVE-1,as_of_ms=13*FIVE+20,
            frozen_breakout_level=101,route='CLOSED_5M_BREAKOUT')
        row=dict(candidate='c',symbol='X',side='long',outcome='stop',net='-1',pattern=p,
            causal_pre_bars=pre,public_post_bars=post,conflicting_close_times=[])
        return row

    def run_row(self,row):return measure(row,history_index([dict(rows=[row])]),lifecycle)

    def test_native_identity_and_first_confirmation(self):
        row=self.fixture();before=deepcopy(row);r=self.run_row(row)
        self.assertEqual(r['confirmation']['state'],'LOCAL_NO_LEVEL_CONTACT_RESUME')
        self.assertEqual(r['relation_to_native_signal'],'AFTER');self.assertEqual(row,before)

    def test_outcome_cannot_select_confirmation(self):
        row=self.fixture();a=self.run_row(row);row.update(outcome='tp1',net='10');b=self.run_row(row)
        self.assertEqual(a['confirmation'],b['confirmation'])

    def test_wrong_native_level_rejected(self):
        row=self.fixture();row['pattern']['frozen_breakout_level']=102
        with self.assertRaisesRegex(ValueError,'not_reproduced'):self.run_row(row)

    def test_late_first_cross_not_hypothetical_live_signal(self):
        row=self.fixture();row['causal_pre_bars'][-1]['received_at_ms']+=FIVE
        row['pattern']['as_of_ms']+=FIVE
        with self.assertRaisesRegex(ValueError,'contemporaneously'):self.run_row(row)

    def test_recorded_forward_conflict_not_silently_used(self):
        row=self.fixture();row['conflicting_close_times']=[row['public_post_bars'][0]['close_time']]
        self.assertEqual(self.run_row(row)['confirmation']['state'],'UNKNOWN_FORWARD_PRICE_CONFLICT')

    def test_missing_forward_not_failure(self):
        row=self.fixture();row['public_post_bars']=[]
        self.assertEqual(self.run_row(row)['confirmation']['state'],'SOURCE_RIGHT_CENSORED')

    def test_future_after_confirmation_cannot_change_it(self):
        row=self.fixture();r=self.run_row(row)
        late=dict(row['public_post_bars'][-1],open_time=15*FIVE,close_time=16*FIVE-1,
            received_at_ms=16*FIVE+10,source_ref='late',low=80,open=90,close=90,high=100)
        row['public_post_bars'].append(late)
        self.assertEqual(self.run_row(row)['confirmation'],r['confirmation'])


if __name__=='__main__':unittest.main()
