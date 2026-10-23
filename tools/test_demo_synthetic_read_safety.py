import unittest
from tools.run_demo_synthetic_protection_e2e import rows

class ReadSafetyTests(unittest.TestCase):
    def test_only_successful_list_is_evidence(self):
        self.assertEqual(rows({'ok':True,'data':[]}),[])
        self.assertEqual(rows({'ok':True,'data':[{'symbol':'BTCUSDT'}]}),[{'symbol':'BTCUSDT'}])

    def test_failures_do_not_masquerade_as_flat(self):
        for response in (None,{}, {'ok':False,'data':[]}, {'ok':True,'data':None},
                         {'ok':True,'data':{}}, {'ok':True,'data':[None]}):
            with self.subTest(response=response), self.assertRaises(RuntimeError):
                rows(response)

if __name__=='__main__': unittest.main()
