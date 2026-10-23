import unittest
from tools.repair_successor_container_dns import render


class ResolverRepairTests(unittest.TestCase):
    def test_sync_only_second_server_changed(self):
        before=b'# keep\nnameserver 8.8.8.8\nnameserver 4.4.4.4\nsearch local\n'
        self.assertEqual(render(before),before.replace(b'4.4.4.4',b'8.8.4.4'))

    def test_manager_options_preserve_server_and_search(self):
        before=b'# keep\nnameserver 192.168.100.254\nsearch local\n'
        result=render(before,True)
        self.assertTrue(result.startswith(before))
        self.assertEqual(result.count(b'nameserver'),1)
        self.assertIn(b'options timeout:1 attempts:2 single-request-reopen\n',result)

    def test_unknown_preimage_never_overwritten(self):
        for before,mode in ((b'nameserver 1.1.1.1\n',False),
                (b'nameserver 8.8.8.8\n',True),
                (b'nameserver 192.168.100.254\noptions timeout:5\n',True)):
            with self.assertRaises(ValueError):render(before,mode)


if __name__=='__main__':unittest.main()
