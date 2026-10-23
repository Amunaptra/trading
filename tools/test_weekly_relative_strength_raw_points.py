import io
import unittest
import zipfile
from tools.reconcile_weekly_relative_strength_raw_points import archive_rows


def zipped(text,names=('data.csv',)):
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w') as archive:
        for name in names:archive.writestr(name,text)
    return stream.getvalue()


class RawArchiveTests(unittest.TestCase):
    def test_header_and_only_requested_timestamp(self):
        text='open_time,open,high,low,close,volume,close_time,quote_volume,count,taker_buy_volume,taker_buy_quote_volume,ignore\n'
        text+='1000,1,2,0.5,1.5,5,1999,6,2,3,4,0\n2000,2,3,1,2.5,6,2999,7,2,4,5,0\n'
        self.assertEqual(archive_rows(zipped(text),{1000}),{1000:[1000.,1.,2.,.5,1.5,5.,1999.,6.,2.,3.,4.]})

    def test_duplicate_requested_timestamp_rejected(self):
        with self.assertRaises(ValueError):archive_rows(zipped('1000,1,2\n1000,1,2\n'),{1000})

    def test_multiple_csv_rejected(self):
        with self.assertRaises(ValueError):archive_rows(zipped('1000,1,2\n',('a.csv','b.csv')),{1000})

    def test_missing_raw_timestamp_is_not_zero(self):
        self.assertEqual(archive_rows(zipped('1000,1,2\n'),{2000}),{})


if __name__=='__main__':unittest.main()
