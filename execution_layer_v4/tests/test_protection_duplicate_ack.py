import unittest
from execution_layer_v4.tests.test_cpc_single_target_protection import MODULE

@unittest.skipIf(MODULE is None, 'runtime imports missing')
class DuplicateAckTests(unittest.TestCase):
    def test_duplicate_is_not_protection_proof(self):
        class Client:
            calls=0
            def submit_algo_order(self, payload):
                self.calls+=1
                return {'ok':False,'error':{'code':-4116}}
        client=Client()
        result=MODULE.submit_protection_order(client,dict(symbol='BTCUSDT',side='SELL',
            type='STOP_MARKET',stopPrice='90',quantity='1',reduceOnly=True,newClientOrderId='fixture'))
        self.assertFalse(result['ok'])
        self.assertTrue(result['requires_reconcile'])
        self.assertEqual(client.calls,1)

    def test_successful_ack_remains_successful(self):
        class Client:
            def submit_algo_order(self,payload): return {'ok':True,'data':{'algoId':1}}
        result=MODULE.submit_protection_order(Client(),dict(symbol='BTCUSDT',side='SELL',
            type='STOP_MARKET',stopPrice='90',quantity='1',reduceOnly=True,newClientOrderId='fixture'))
        self.assertTrue(result['ok'])

if __name__=='__main__': unittest.main()
