import copy
import unittest
from tools.persist_successor_dns_config import planned,OPTIONS,SERVERS


class PersistDnsTests(unittest.TestCase):
    def fixture(self):
        return {'services':{'v4-manager':{'dns':['192.168.100.254'],'command':['keep']},
            'v4-sync':{'command':['keep']},'collector':{'keep':True}},'x-runtime':{'keep':True}}

    def test_only_two_fields_and_no_input_mutation(self):
        old=self.fixture();saved=copy.deepcopy(old);new=planned(old)
        self.assertEqual(old,saved)
        self.assertEqual(new['services']['v4-manager']['dns_opt'],OPTIONS)
        self.assertEqual(new['services']['v4-sync']['dns'],SERVERS)
        self.assertEqual(new['services']['collector'],old['services']['collector'])
        self.assertEqual(new['x-runtime'],old['x-runtime'])

    def test_idempotent(self):
        new=planned(self.fixture());self.assertEqual(planned(new),new)

    def test_dns_drift_rejected(self):
        for name,key,value in [('v4-manager','dns',['1.1.1.1']),
            ('v4-manager','dns_opt',['rotate']),('v4-sync','dns',['4.4.4.4'])]:
            old=self.fixture();old['services'][name][key]=value
            with self.assertRaises(ValueError):planned(old)


if __name__=='__main__':unittest.main()
