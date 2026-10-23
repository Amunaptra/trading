from copy import deepcopy
from decimal import Decimal
import json
import os
from pathlib import Path
import unittest
from tools.analyze_successor_first_post_clock_stop_20261017 import analyze


class FirstPostClockStopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root=Path(os.environ.get('SUCCESSOR_FIRST_POST_CLOCK_PACK',
                               'data_lake/research/successor_first_post_clock_stop_20261017_v1'))
        cls.inputs={key:json.loads((root/name).read_bytes()) for key,name in
                    [('capture','owner_capture.json'),('original','original_source.json'),('followup','followup.json')]}

    def test_exact_cash_and_unknown_boundaries(self):
        original=deepcopy(self.inputs)
        out=analyze(**self.inputs)
        self.assertEqual(Decimal(out['gross_cash']),Decimal('-4.1334900'))
        self.assertEqual(out['exchange_entry_age_from_quote_ms'],888)
        self.assertEqual(out['commission_and_canonical_net'],'NOT_CAPTURED_HERE')
        self.assertTrue(out['single_case_not_strategy_effect'])
        self.assertEqual(original,self.inputs)

    def test_tampered_source_refused(self):
        inputs=deepcopy(self.inputs)
        inputs['original']['source']['event']['results']['long']['signal_reference']=123
        with self.assertRaisesRegex(ValueError,'source_record_checksum'):
            analyze(**inputs)

    def test_changed_exit_quantity_refused(self):
        inputs=deepcopy(self.inputs)
        inputs['capture']['owner']['exit_order']['executedQty']='1265'
        with self.assertRaisesRegex(ValueError,'natural_conserved_original_stop'):
            analyze(**inputs)

    def test_foreign_manual_exit_not_natural(self):
        inputs=deepcopy(self.inputs)
        inputs['capture']['owner']['exit_order']['clientOrderId']='manual'
        with self.assertRaisesRegex(ValueError,'natural_conserved_original_stop'):
            analyze(**inputs)

    def test_missing_forward_is_not_guessed(self):
        inputs=deepcopy(self.inputs)
        inputs['followup']['public_followups'].pop(next(iter(inputs['followup']['public_followups'])))
        with self.assertRaisesRegex(ValueError,'two_forward_records_required'):
            analyze(**inputs)


if __name__=='__main__':unittest.main()
