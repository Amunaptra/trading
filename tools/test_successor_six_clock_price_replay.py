import base64
import copy
import gzip
import hashlib
import json
import os
from pathlib import Path
from unittest import TestCase
from tools.replay_successor_six_clock_price_owners import decode,price_signature,replay,context_projection


class ReplayTests(TestCase):
    @classmethod
    def setUpClass(cls):
        root=Path(__file__).resolve().parents[1]/'research_lab/reports'
        path=Path(os.environ.get('SUCCESSOR_PRICE_REPLAY_FIXTURE',root/'successor_six_clock_all_price_inputs_20261014_v1.json'))
        cls.source=json.loads(path.read_bytes())

    def body(self,row):
        return json.loads(gzip.decompress(base64.b64decode(row['archive']['gzip_base64'])))

    def replace_archive(self,row,body):
        raw=json.dumps(body,sort_keys=True).encode();a=row['archive']
        a.update(raw_bytes=len(raw),raw_sha256=hashlib.sha256(raw).hexdigest(),
            gzip_base64=base64.b64encode(gzip.compress(raw)).decode())

    def test_actual_prefix_receipts_and_source_prices_agree(self):
        at,receipts=decode(self.source['rows'][0])
        self.assertEqual(len(receipts),24)
        self.assertLess(receipts[-1]['close_time'],at)

    def test_original_archive_hash_tamper_rejected(self):
        row=copy.deepcopy(self.source['rows'][0]);row['archive']['raw_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'archive_integrity'):decode(row)

    def test_future_receipt_or_source_price_revision_rejected(self):
        for mode in ('future','revision'):
            row=copy.deepcopy(self.source['rows'][0]);body=self.body(row)
            if mode=='future':body['work']['receipts'][0]['received_at_ms']=body['as_of_ms']+1
            else:body['work']['source']['bars'][0]['high']='100'
            self.replace_archive(row,body)
            with self.assertRaises(ValueError):decode(row)

    def test_partial_population_cannot_be_described_as_whole(self):
        source=dict(self.source,rows=self.source['rows'][:-1])
        with self.assertRaisesRegex(ValueError,'whole_original_population'):replay(source,{})

    def test_missing_hour_context_does_not_block_price_carrier_or_invent_features(self):
        row=next(r for r in self.source['rows'] if 'decision_time' not in r['results']['long'])
        clock,availability=context_projection(row)
        self.assertEqual((clock+1)%3600000,0)
        self.assertLessEqual(clock,row['close_time'])
        self.assertEqual(availability,dict(long=False,short=False))
        self.assertNotIn('decision_time',row['results']['long'])

    def test_signature_compares_decimal_prices_not_receipt_revisions(self):
        row=self.source['rows'][0];receipt=self.body(row)['work']['receipts'][0]
        changed=dict(receipt,received_at_ms=receipt['received_at_ms']+1,
            close=str(receipt['close'])+'0')
        self.assertEqual(price_signature(receipt),price_signature(changed))
        changed['high']='100'
        self.assertNotEqual(price_signature(receipt),price_signature(changed))
