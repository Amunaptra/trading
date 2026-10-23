import copy
import json
import os
from pathlib import Path
from unittest import TestCase
from tools.successor_original_context_index import OriginalContextIndex


class ContextIndexTests(TestCase):
    @classmethod
    def setUpClass(cls):
        path=Path(os.environ.get('SUCCESSOR_CONTEXT_FIXTURE',Path(__file__).resolve().parents[1]/
            'research_lab/reports/successor_six_clock_original_contexts_20261014_v1.json'))
        cls.row=json.loads(path.read_bytes())['contexts'][0]

    def values(self,row=None):
        row=copy.deepcopy(row or self.row);event=row['event']
        index=OriginalContextIndex(dict(contexts=[row],frozen_reference_rows=[]))
        native=dict(decision_time=event['decision_time'],regime_context=event['structures']['long']['regime'])
        return index,event,native

    def test_original_full_inventory_hash_and_identity(self):
        index,event,native=self.values()
        barriers,quality=index.barriers(event['symbol'],'long',event['decision_time'],event['recorded_at_ms'],native)
        self.assertEqual(len(barriers),event['barrier_counts']['long'])
        self.assertEqual(quality,'ORIGINAL_FULL_CONTEXT_INVENTORY_VISIBLE')

    def test_future_context_is_not_backdated(self):
        index,event,native=self.values()
        barriers,quality=index.barriers(event['symbol'],'long',event['decision_time'],event['recorded_at_ms']-1,native)
        self.assertEqual(barriers,[]);self.assertEqual(quality,'ORIGINAL_CONTEXT_NOT_YET_VISIBLE')

    def test_missing_original_context_is_not_filled_from_later_capture(self):
        index,event,_=self.values()
        self.assertEqual(index.barriers(event['symbol'],'long',event['decision_time'],event['recorded_at_ms'],{})[1],
            'ORIGINAL_CONTEXT_NOT_READY')

    def test_archive_hash_tamper_or_structure_mismatch_rejected(self):
        row=copy.deepcopy(self.row);row['event']['barriers_sha256']='0'*64
        index,event,native=self.values(row)
        with self.assertRaisesRegex(ValueError,'archive_integrity'):
            index.barriers(event['symbol'],'long',event['decision_time'],event['recorded_at_ms'],native)
        index,event,native=self.values();native['regime_context']={}
        with self.assertRaisesRegex(ValueError,'identity_conflict'):
            index.barriers(event['symbol'],'long',event['decision_time'],event['recorded_at_ms'],native)

    def test_duplicate_context_variants_not_silently_selected(self):
        with self.assertRaisesRegex(ValueError,'ambiguous'):
            OriginalContextIndex(dict(contexts=[self.row,self.row],frozen_reference_rows=[]))

    def test_reference_visibility_uses_record_and_measurement_clocks(self):
        ref=dict(symbol='TEST',side='long',decision_time=10,as_of_ms=20)
        index=OriginalContextIndex(dict(contexts=[],frozen_reference_rows=[dict(reference=ref,recorded_at_ms=21)]))
        self.assertEqual(index.references('TEST',10,20),[])
        self.assertEqual(index.references('TEST',10,21),[ref])
