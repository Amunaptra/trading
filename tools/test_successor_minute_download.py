import io
from pathlib import Path
import tempfile
import unittest
import zipfile
from tools.download_successor_minute_archives import checksum,verify_zip


class MinuteDownloadTests(unittest.TestCase):
    def test_checksum_filename_bound(self):
        self.assertEqual(checksum('a'*64+'  TEST.zip\n','TEST.zip'),'a'*64)
        for raw in ('a'*64+' OTHER.zip','bad TEST.zip','a'*64+' TEST.zip extra'):
            with self.assertRaises(ValueError):checksum(raw,'TEST.zip')

    def test_only_futures_header_single_member_allowed(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'a.zip'
            with zipfile.ZipFile(p,'w') as z:
                z.writestr('a.csv','open_time,close_time,open,high,low,close,quote_volume\n')
            verify_zip(p)
            with zipfile.ZipFile(p,'a') as z:z.writestr('b.csv','bad')
            with self.assertRaisesRegex(ValueError,'member_bound'):verify_zip(p)

    def test_non_header_data_not_assumed_to_be_valid_archive(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'a.zip'
            with zipfile.ZipFile(p,'w') as z:z.writestr('a.csv','1,2,3,4,5,6,7\n')
            with self.assertRaisesRegex(ValueError,'header'):verify_zip(p)


if __name__=='__main__':unittest.main()
