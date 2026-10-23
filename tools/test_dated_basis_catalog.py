import unittest
from tools.inventory_dated_basis_sources import parse_listing


class CatalogTests(unittest.TestCase):
    def fixture(self,extra,truncated='false'):
        return ('<ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
                '<Prefix>data/futures/um/monthly/klines/BTCUSDT_</Prefix>'
                '<IsTruncated>'+truncated+'</IsTruncated>'+extra+'</ListBucketResult>').encode()

    def test_dated_names_not_perpetual_names(self):
        extra='<CommonPrefixes><Prefix>data/futures/um/monthly/klines/BTCUSDT_260925/</Prefix></CommonPrefixes>'
        result=parse_listing(self.fixture(extra),'data/futures/um/monthly/klines/BTCUSDT_','dated','BTCUSDT')
        self.assertEqual(result['names'],['BTCUSDT_260925'])

    def test_truncation_not_complete_inventory(self):
        result=parse_listing(self.fixture('',truncated='true'),'data/futures/um/monthly/klines/BTCUSDT_','dated','BTCUSDT')
        self.assertFalse(result['complete'])

    def test_wrong_instrument_rejected(self):
        extra='<CommonPrefixes><Prefix>data/futures/um/monthly/klines/BTCUSDT/</Prefix></CommonPrefixes>'
        with self.assertRaisesRegex(ValueError,'dated_catalog_identity'):
            parse_listing(self.fixture(extra),'data/futures/um/monthly/klines/BTCUSDT_','dated','BTCUSDT')


if __name__=='__main__':
    unittest.main()
