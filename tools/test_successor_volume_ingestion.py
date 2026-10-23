"""Staged adapter -> admission -> checkpoint, no transport or financial worker."""
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from research_lab.cpc_successor_v1.bar_volume_v3 import volume_evidence,merge_same_price_volume
from research_lab.cpc_successor_v1 import history_checkpoint_v2 as checkpoint
from research_lab.cpc_successor_v1.tests import test_entry_admission_v2 as admission_tests
from research_lab.cpc_successor_v1.tests import test_history_checkpoint_v2 as history_tests

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('research_lab.cpc_successor_v1.entry_admission_volume_candidate',
    ROOT/'tmp/successor_volume_contract/entry_admission_v2.py')
candidate=importlib.util.module_from_spec(spec);sys.modules[spec.name]=candidate;spec.loader.exec_module(candidate)


class VolumeIngestionTests(unittest.TestCase):
    def test_volume_survives_bounded_history_and_restart_without_admission(self):
        rows=history_tests.history()
        for i,row in enumerate(rows):row.update(volume=i+1,volume_quality='OK')
        core=candidate.ClosedBarAdmission(('AAAUSDT',),candidate.AdmissionBounds())
        core.seed('AAAUSDT',rows,as_of_ms=history_tests.NOW)
        exported=core.export_history()
        self.assertEqual(24,exported['AAAUSDT'][-1]['volume'])
        saved=json.loads(checkpoint.envelope(exported,saved_at_ms=history_tests.NOW,**history_tests.CONTRACT))
        restored=candidate.ClosedBarAdmission(('AAAUSDT',),candidate.AdmissionBounds())
        restored.restore_history(saved['histories'],as_of_ms=history_tests.NOW)
        self.assertEqual(exported,restored.export_history())
        self.assertEqual([],restored.take_batch(as_of_ms=history_tests.NOW))
        data=volume_evidence(exported['AAAUSDT'],symbol='AAAUSDT',as_of_ms=history_tests.NOW,max_close_delay_ms=1000)
        self.assertEqual(24,data['bars'][-1]['volume'])

    def test_live_queue_receipt_keeps_volume_and_native_price_evidence(self):
        original_class=admission_tests.ClosedBarAdmission
        try:
            admission_tests.ClosedBarAdmission=candidate.ClosedBarAdmission
            core,args,row=admission_tests.prepared()
        finally:admission_tests.ClosedBarAdmission=original_class
        row.update(volume='123',volume_quality='OK')
        core.ingest(row,as_of_ms=args['as_of_ms'])
        work=core.take_batch(as_of_ms=args['as_of_ms'])[0]
        self.assertEqual(123,work['receipts'][-1]['volume'])
        self.assertNotIn('volume',work['source']['bars'][-1])
        self.assertEqual('CLOSED_BAR_WORK_READY',work['status'])

    def test_conflict_clock_is_not_backdated_or_refreshed_by_duplicates(self):
        first=dict(history_tests.history()[-1],volume=10,volume_quality='OK')
        second=dict(first,volume=12,received_at_ms=first['received_at_ms']+10)
        merged=merge_same_price_volume(first,second)
        self.assertEqual(first['received_at_ms'],merged['received_at_ms'])
        self.assertEqual(second['received_at_ms'],merged['volume_observed_at_ms'])
        again=merge_same_price_volume(merged,dict(second,received_at_ms=second['received_at_ms']+10))
        self.assertEqual(merged['volume_observed_at_ms'],again['volume_observed_at_ms'])
        before=volume_evidence([merged],symbol='AAAUSDT',as_of_ms=first['received_at_ms'],max_close_delay_ms=1000)
        self.assertEqual('NOT_YET_VISIBLE',before['bars'][-1]['volume_quality'])

    def test_arbitrary_extra_fields_not_added_to_hot_cache(self):
        row=dict(history_tests.history()[-1],volume='x'*10000,payload={'huge':'object'})
        bounded=candidate._bounded_row(row)
        self.assertNotIn('payload',bounded)
        self.assertEqual('INVALID',bounded['volume_quality'])
        self.assertIsNone(bounded['volume'])


def load_tests(loader,standard,pattern):
    for module,base in ((admission_tests,admission_tests.AdmissionTests),
                        (history_tests,history_tests.HistoryCheckpointTests)):
        def setUp(self,module=module):
            self.original=module.ClosedBarAdmission
            module.ClosedBarAdmission=candidate.ClosedBarAdmission
        def tearDown(self,module=module):module.ClosedBarAdmission=self.original
        regression=type('Candidate'+base.__name__,(base,),{'setUp':setUp,'tearDown':tearDown})
        standard.addTests(loader.loadTestsFromTestCase(regression))
    return standard


if __name__=='__main__':unittest.main()
