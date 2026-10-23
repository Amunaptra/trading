"""Cold read recovery must not accept stale evidence or repeated failures."""
import unittest
from unittest.mock import Mock
from tools.test_successor_parallel_demo import final_account_after_cleanup
from tools.verify_successor_full_universe import DemoAccountReadUnavailable
from tools.test_successor_parallel_demo import controlled_symbols,batch_passed


class FinalReadRecoveryTests(unittest.TestCase):
    def test_loaded_symbols_stay_whitelisted_distinct_and_bounded(self):
        selected='ETHUSDT,SOLUSDT,XRPUSDT,BNBUSDT,DOGEUSDT,LINKUSDT,TRXUSDT'
        self.assertEqual(len(controlled_symbols(False,True,selected,loaded_capacity=True)),7)
        for requested in (None,'ETHUSDT,ETHUSDT','UNKNOWNUSDT',','.join(['ETHUSDT']*10)):
            with self.assertRaises(ValueError):controlled_symbols(False,True,requested,loaded_capacity=True)
        with self.assertRaises(ValueError):controlled_symbols(True,True,selected,loaded_capacity=True)

    def test_loaded_seven_must_all_protect_within_original_deadline(self):
        plans=[dict(candidate_id=str(i)) for i in range(7)]
        attempts=[dict(candidate_id=str(i),status='PROTECTED_OPEN',finished_at_ms=14999) for i in range(7)]
        cleanup=[dict(candidate_id=str(i),result=dict(status='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED')) for i in range(7)]
        self.assertTrue(batch_passed(plans,attempts,cleanup,[],1,False,loaded_expected=7))
        self.assertFalse(batch_passed(plans,attempts,cleanup,[],1,True))
        attempts[-1]['finished_at_ms']=15001
        self.assertFalse(batch_passed(plans,attempts,cleanup,[],1,False,loaded_expected=7))

    def test_loaded_count_cannot_weaken_full_ten_or_mixed_mode(self):
        for count in (True,0,10):
            self.assertFalse(batch_passed([],[],[],[],1,False,loaded_expected=count))
        self.assertFalse(batch_passed([],[],[],[],1,True,loaded_expected=7))

    def error(self,code,status=None):
        return DemoAccountReadUnavailable(dict(error={'code':code},http_status=status))

    def test_healthy_read_once_same_evidence_object(self):
        evidence={'fresh':True}; read=Mock(return_value=evidence)
        account,events=final_account_after_cleanup('root',read)
        self.assertIs(account,evidence); self.assertEqual(events,[]); read.assert_called_once_with('root')

    def test_transient_read_requires_independent_fresh_success(self):
        for error in (self.error('ReadTimeout'),self.error('ConnectTimeout'),self.error('ConnectionError'),self.error(-1,503)):
            evidence={'fresh':True}; read=Mock(side_effect=[error,evidence])
            account,events=final_account_after_cleanup('root',read)
            self.assertIs(account,evidence); self.assertEqual(read.call_count,2)
            self.assertEqual(events[0]['recovery'],'NEW_AUTHENTICATED_FINAL_READ')

    def test_second_failure_propagates_without_third_read(self):
        read=Mock(side_effect=[self.error('ReadTimeout'),self.error('ConnectTimeout')])
        with self.assertRaises(DemoAccountReadUnavailable):final_account_after_cleanup('root',read)
        self.assertEqual(read.call_count,2)

    def test_auth_schema_and_protection_failures_never_retry(self):
        for error in (self.error(-2015,401),self.error('UNAVAILABLE'),ValueError('missing protection'),OSError('local IO')):
            read=Mock(side_effect=error)
            with self.assertRaises(type(error)):final_account_after_cleanup('root',read)
            self.assertEqual(read.call_count,1)


if __name__=='__main__':unittest.main()
