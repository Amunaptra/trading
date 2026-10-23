import unittest
from tools.verify_successor_full_universe import account_read_diagnostic, DemoAccountReadUnavailable


class AccountReadDiagnosticTests(unittest.TestCase):
    def test_numeric_exchange_rejection_and_http_status(self):
        self.assertEqual(account_read_diagnostic(dict(error={'code':-1021,'msg':'not copied'},http_status=400)),
            dict(method='GET',path='/fapi/v2/account',http_status=400,error_code=-1021))

    def test_transport_failure_keeps_only_safe_type(self):
        self.assertEqual(account_read_diagnostic(dict(error={'code':'ReadTimeout'},http_status=None))['error_code'],
                         'ReadTimeout')

    def test_raw_signed_urls_or_unknown_schema_never_leak(self):
        for result in (None,{},dict(error='raw body'),dict(error={'code':'https://secret/?signature=raw'},http_status=True),
                       dict(error={'code':True},http_status=999)):
            out=account_read_diagnostic(result)
            self.assertEqual(out['error_code'],'UNAVAILABLE')
            self.assertIsNone(out['http_status'])

    def test_existing_failure_contract_preserved(self):
        error=DemoAccountReadUnavailable(dict(error={'code':'ConnectionError'}))
        self.assertIsInstance(error,ValueError)
        self.assertEqual(str(error),'authenticated_demo_account_unavailable')
        self.assertEqual(error.read_diagnostic['error_code'],'ConnectionError')


if __name__=='__main__':
    unittest.main()
