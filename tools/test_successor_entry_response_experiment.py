"""Pure process-only request contract; does not invoke the Demo runner."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from pathlib import Path
import tools
tools.__path__=[str(Path(__file__).resolve().parent), *tools.__path__]
from tools.experiment_successor_entry_response import sender


class ResponseExperimentTests(unittest.TestCase):
    def test_ack_changes_only_response_and_does_not_mutate_plan_request(self):
        request=dict(symbol='ETHUSDT',quantity='0.01',type='LIMIT',timeInForce='IOC',
                     price='123',newClientOrderId='csv2_exact',newOrderRespType='RESULT')
        before=deepcopy(request); client=Mock(); gateway=SimpleNamespace(client=client)
        sender('ACK')(gateway,request)
        client.submit_order.assert_called_once_with(dict(before,newOrderRespType='ACK'))
        self.assertEqual(request,before)

    def test_result_control_uses_one_identical_order_call(self):
        request=dict(symbol='ETHUSDT'); client=Mock(); gateway=SimpleNamespace(client=client)
        result=sender('RESULT')(gateway,request)
        self.assertIs(result,client.submit_order.return_value)
        client.submit_order.assert_called_once_with(dict(request,newOrderRespType='RESULT'))

    def test_transport_exception_preserved_with_no_retry(self):
        client=Mock(); client.submit_order.side_effect=TimeoutError('controlled')
        with self.assertRaises(TimeoutError):sender('ACK')(SimpleNamespace(client=client),{})
        self.assertEqual(client.submit_order.call_count,1)

    def test_unrecognized_response_cannot_construct_sender(self):
        for value in (None,'FULL','ack',True):
            with self.assertRaises(ValueError):sender(value)


if __name__=='__main__':unittest.main()
