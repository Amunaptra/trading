import io
import unittest
import zipfile
from tools.acquire_weekly_relative_strength_archives import archive_audit,safe_url


def zipped(name,text):
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w') as archive:archive.writestr(name,text)
    return stream.getvalue()


class ArchiveAcquisitionTests(unittest.TestCase):
    def task(self):
        return dict(kind='klines',symbol='BTCUSDT',month='2026-05',relative_path='klines/BTCUSDT/1h/BTCUSDT-1h-2026-05.zip')

    def bars(self):
        header='open_time,open,high,low,close,volume,close_time,quote_volume,count,taker_buy_volume,taker_buy_quote_volume,ignore\n'
        # A legitimate partial listing month, with one missing internal hour.
        return header+'1777593600000,1,2,0.5,1.5,2,1777597199999,3,4,1,1,0\n1777600800000,1,2,0.5,1.5,2,1777604399999,3,4,1,1,0\n'

    def test_partial_month_kept_gap_explicit(self):
        audit=archive_audit(zipped('BTCUSDT-1h-2026-05.csv',self.bars()),self.task())
        self.assertEqual((audit['row_count'],audit['missing_internal_hours']),(2,1))

    def test_nan_price_rejected(self):
        with self.assertRaises(ValueError):archive_audit(zipped('BTCUSDT-1h-2026-05.csv',self.bars().replace(',1,2,0.5,1.5,',',nan,2,0.5,1.5,',1)),self.task())

    def test_wrong_member_rejected(self):
        with self.assertRaises(ValueError):archive_audit(zipped('OTHER.csv',self.bars()),self.task())

    def test_unicode_cdn_path_encoded(self):
        url=safe_url('https://data.binance.vision/data/futures/um/monthly/fundingRate/币安人生USDT/file.zip')
        self.assertIn('%E5',url)
        self.assertNotIn('币',url)

    def test_api_or_redirect_host_not_allowed(self):
        for url in ['https://fapi.binance.com/fapi/v1/klines','https://data.binance.vision.evil.com/data/futures/um/monthly/a.zip','https://data.binance.vision/data/futures/um/monthly/../a.zip']:
            with self.subTest(url=url),self.assertRaises(ValueError):safe_url(url)

    def test_funding_cadence_preserved(self):
        task=dict(kind='fundingRate',symbol='BTCUSDT',month='2026-05',relative_path='fundingRate/BTCUSDT/BTCUSDT-fundingRate-2026-05.zip')
        text='calc_time,funding_interval_hours,last_funding_rate\n1777593600000,4,0.0001\n1777608000000,4,-0.0001\n'
        audit=archive_audit(zipped('BTCUSDT-fundingRate-2026-05.csv',text),task)
        self.assertEqual(audit['interval_hours'],[4])


if __name__=='__main__':unittest.main()
