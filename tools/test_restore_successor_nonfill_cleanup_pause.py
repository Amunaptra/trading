import copy
import unittest
from tools.restore_successor_nonfill_cleanup_pause import validate,terminal,triggered_terminal


class CleanupRecoveryTests(unittest.TestCase):
    def fixture(self):
        p=dict(test_kind='SYNTHETIC_DEMO_ENGINEERING_ONLY',status='BATCH_DRAINED',
            phase='SUPPLEMENTAL_LIMIT_NONFILL',symbols=['ETHUSDT'],capacity_target=1,nonfill_probe=True,
            plans=[{}],attempts=[dict(candidate_id='a',status='PROTECTED_OPEN')],
            cleanup=[dict(candidate_id='a',result=dict(status='OWNED_EXIT_FLAT_LEG_CLEANUP_VERIFIED'))],
            supplemental=dict(response=dict(ok=True),nonfill_verified=False))
        original=dict(mode='ACTIVE_DEMO',orders_enabled=True)
        return p,original,dict(original,orders_enabled=False)

    def test_exact_failed_test_and_policy_only(self):validate(*self.fixture())

    def test_other_phase_kind_capacity_or_unverified_cleanup_rejected(self):
        for key,value in dict(status='BATCH_FAILED_ENTRIES_PAUSED',phase='PLAN_CREATION',
                test_kind='NATURAL',symbols=['SOLUSDT'],capacity_target=2,nonfill_probe=False).items():
            args=list(self.fixture());args[0][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):validate(*args)
        args=list(self.fixture());args[0]['cleanup'][0]['result']['status']='UNKNOWN'
        with self.assertRaises(ValueError):validate(*args)

    def test_policy_drift_rejected(self):
        args=list(self.fixture());args[2]['orders_enabled']=True
        with self.assertRaises(ValueError):validate(*args)

    def test_only_untriggered_terminal_order_accepted(self):
        p=dict(algoStatus='CANCELED',actualOrderId='',triggerTime=0);terminal(p)
        for change in (dict(algoStatus='NEW'),dict(actualOrderId='123'),dict(triggerTime=1)):
            with self.assertRaises(ValueError):terminal(dict(p,**change))

    def test_final_phase_requires_complete_triggered_cleanup_evidence(self):
        args=list(self.fixture());args[0]['phase']='FINAL_FRESH_EMPTY_BOUNDARY'
        supplemental=args[0]['supplemental']
        supplemental.update(nonfill_verified=True,cleanup_verified=True,child_cancel=dict(verified=True),
                            production_child_verification=dict(successor_child_verified=True))
        validate(*args)
        for key in ('nonfill_verified','cleanup_verified','child_cancel','production_child_verification'):
            bad=copy.deepcopy(args);bad[0]['supplemental'].pop(key)
            with self.assertRaises(ValueError):validate(*bad)

    def test_triggered_child_terminal_exact_identity_and_zero_fill(self):
        request=dict(symbol='ETHUSDT',side='BUY',positionSide='BOTH',timeInForce='GTC',quantity='0.039',price='2451.48')
        parent=dict(actualOrderId='12',algoStatus='TRIGGERED',triggerTime=123)
        child=dict(orderId=12,symbol='ETHUSDT',side='BUY',positionSide='BOTH',timeInForce='GTC',
                   type='LIMIT',reduceOnly=True,origQty='0.039',price='2451.48',status='CANCELED',executedQty='0')
        triggered_terminal(request,parent,child,'12')
        for change in (dict(orderId=13),dict(executedQty='0.001'),dict(status='NEW'),dict(symbol='SOLUSDT')):
            with self.assertRaises(ValueError):triggered_terminal(request,parent,dict(child,**change),'12')
