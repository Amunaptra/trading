from copy import deepcopy
import gzip
import hashlib
import json
import os
from pathlib import Path
import unittest
from tools.audit_successor_source_order_contract import price_contract,terminal_entry

BASE=Path(__file__).resolve().parents[1]


class SourceContractTests(unittest.TestCase):
    def test_terminal_partial_ioc_is_real_fill_not_failed_entry(self):
        self.assertTrue(terminal_entry(dict(status='EXPIRED',timeInForce='IOC',executedQty='9',origQty='2044')))

    def test_expired_zero_or_non_ioc_does_not_become_fill(self):
        for qty,tif in [('0','IOC'),('9','GTC')]:
            with self.assertRaises(ValueError):terminal_entry(dict(status='EXPIRED',timeInForce=tif,executedQty=qty,origQty='2044'))

    def test_filled_status_requires_complete_quantity(self):
        self.assertFalse(terminal_entry(dict(status='FILLED',timeInForce='IOC',executedQty='9',origQty='9')))
        with self.assertRaises(ValueError):terminal_entry(dict(status='FILLED',timeInForce='IOC',executedQty='9',origQty='10'))

    def setUp(self):
        folder=Path(os.environ.get('SUCCESSOR_FOLLOWUP_FIXTURES',str(BASE/'research_lab/reports')))
        self.rows=json.loads(gzip.decompress((folder/'successor_matched_followup_sources_20261015_v1.json.gz').read_bytes()))['rows']
        self.policy=json.loads(Path(os.environ.get('SUCCESSOR_ENTRY_POLICY',str(BASE/'research_lab/config/cpc_successor_entry_window_v2.json'))).read_bytes())

    def test_existing_sixteen_all_outcomes_exact_without_mutation(self):
        original=deepcopy(self.rows)
        for r in self.rows:self.assertTrue(price_contract(r,self.policy)['price_contract_exact'])
        self.assertEqual(original,self.rows)

    def test_consistently_rehashed_wrong_source_target_still_detected(self):
        r=deepcopy(self.rows[0]);r['original_native_result']['target_price']+=.01
        r['original_pattern_event']['results'][r['cash']['side']]=deepcopy(r['original_native_result'])
        r['record_sha256']=hashlib.sha256(json.dumps(r['original_pattern_event'],sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
        with self.assertRaisesRegex(ValueError,'price_contract_mismatch:target_price'):price_contract(r,self.policy)


if __name__=='__main__':unittest.main()
