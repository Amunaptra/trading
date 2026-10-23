import copy
import json
from pathlib import Path
import tempfile
import unittest
from tools.extract_successor_formation_archive import extract
from tools.test_successor_unselected_formation import fixture
from research_lab.cpc_successor_v1.segmented_audit_v2 import SegmentedAuditWriter,canonical,digest

CONTRACTS=dict(membership='a'*64,feed='b'*64,entry='c'*64)


class ArchiveTests(unittest.TestCase):
    def test_frozen_committed_head_reproduces_prefix_after_writer_appends(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);seed,payload=self.setup_archive(root)
            captured=json.loads((root/'durable_head.json').read_bytes())
            first=extract(root,seed,CONTRACTS)
            payload=dict(payload,kind='OTHER_EVENT',recorded_at_ms=payload['recorded_at_ms']+1)
            with SegmentedAuditWriter(root) as writer:writer.append_batch([payload])
            self.assertEqual(first,extract(root,seed,CONTRACTS,captured_head=captured))

    def setup_archive(self,root):
        value=fixture();row=copy.deepcopy(value['histories']['TESTUSDT'][-1])
        value['histories']['TESTUSDT']=value['histories']['TESTUSDT'][:-1]
        value['saved_at_ms']=value['histories']['TESTUSDT'][-1]['received_at_ms']
        payload=dict(kind='LIVE_CLOSED_RECEIPT',receipt=row,recorded_at_ms=row['received_at_ms']+1,
            membership_sha256=CONTRACTS['membership'],policy_sha256=CONTRACTS['feed'],entry_policy_sha256=CONTRACTS['entry'])
        with SegmentedAuditWriter(root) as writer:writer.append_batch([payload])
        return value,payload

    def test_committed_cutoff_ignores_uncommitted_suffix_preserves_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);seed,_=self.setup_archive(root)
            path=next(root.glob('date=*/segment=*'))
            with path.open('ab') as stream:stream.write(b'UNCOMMITTED_TORN_SUFFIX')
            before=path.read_bytes();result=extract(root,seed,CONTRACTS)
            self.assertEqual(len(result['histories']['TESTUSDT']),1)
            self.assertEqual(path.read_bytes(),before);self.assertTrue(result['proof']['terminal_head_verified'])
            self.assertFalse(result['proof']['genesis_or_prior_partition_verified'])

    def test_corrupt_record_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);seed,_=self.setup_archive(root);path=next(root.glob('date=*/segment=*'))
            raw=path.read_bytes();path.write_bytes(raw.replace(b'LIVE_CLOSED_RECEIPT',b'LIVE_CLOSED_RECEIPX'))
            with self.assertRaisesRegex(ValueError,'checksum'):extract(root,seed,CONTRACTS)

    def test_contract_drift_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);seed,_=self.setup_archive(root)
            with self.assertRaisesRegex(ValueError,'contract_drift'):extract(root,seed,dict(CONTRACTS,feed='d'*64))

    def test_changed_head_anchor_even_rehashed_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);seed,_=self.setup_archive(root);path=root/'durable_head.json'
            value=json.loads(path.read_bytes());value['head']['previous_record_sha256']='f'*64
            value['head_sha256']=digest(canonical(value['head']));path.write_bytes(canonical(value))
            with self.assertRaisesRegex(ValueError,'anchor_mismatch'):extract(root,seed,CONTRACTS)

    def test_missing_adjacent_receipt_is_unknown_not_reseed(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);seed,payload=self.setup_archive(root)
            row=payload['receipt']
            for key in ('open_time','close_time','received_at_ms','event_time_ms','volume_observed_at_ms'):
                if key in row:row[key]+=600000
            payload['recorded_at_ms']=row['received_at_ms']+1
            with SegmentedAuditWriter(root) as writer:writer.append_batch([payload])
            self.assertEqual(extract(root,seed,CONTRACTS)['unavailable'][0]['reason'],'archive_closed_bar_gap')

if __name__=='__main__':unittest.main()
