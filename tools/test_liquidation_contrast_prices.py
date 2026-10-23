import io
import unittest
import zipfile
from tools.acquire_liquidation_contrast_prices import audit_day


def make_zip(text):
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w') as archive:archive.writestr('BTCUSDT-5m-2026-10-07.csv',text)
    return stream.getvalue()


class PriceDayTests(unittest.TestCase):
    def text(self):
        start=1791331200000
        return 'open_time,open,high,low,close,close_time\n'+f'{start},1,2,.5,1.5,{start+299999}\n'

    def test_partial_archive_is_not_fabricated_full_day(self):
        audit=audit_day(make_zip(self.text()),'BTCUSDT','2026-10-07')
        self.assertEqual(audit['rows'],1)

    def test_wrong_day_rejected(self):
        with self.assertRaises(ValueError):audit_day(make_zip(self.text()),'BTCUSDT','2026-10-08')

    def test_nonfinite_price_rejected(self):
        with self.assertRaises(ValueError):audit_day(make_zip(self.text().replace(',1,2,',',nan,2,')),'BTCUSDT','2026-10-07')


if __name__=='__main__':unittest.main()
