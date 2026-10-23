import json,tempfile,unittest
from pathlib import Path
from tools.read_successor_committed_window import scan,canonical,digest


class CommittedWindowTests(unittest.TestCase):
    def create(self,root,*,days=('2026-10-09','2026-10-10')):
        previous='e'*64;last=None
        for day in days:
            folder=root/('date='+day);folder.mkdir()
            row=dict(kind='TEST',previous_record_sha256=previous,value=day)
            previous=digest(canonical(row));row['record_sha256']=previous
            raw=canonical(row)+b'\n';last=folder/'segment=000001.jsonl';last.write_bytes(raw)
        head=dict(day=days[-1],segment=1,segment_bytes=len(raw),daily_bytes=len(raw),previous_record_sha256=previous)
        captured=dict(head=head,head_sha256=digest(canonical(head)))
        (root/'durable_head.json').write_bytes(canonical(captured))
        return last,captured

    def test_cross_partition_chain_and_frozen_torn_suffix(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);last,captured=self.create(root);last.write_bytes(last.read_bytes()+b'TORN')
            before=last.read_bytes();rows=[];proof=scan(root,'2026-10-09',rows.append,captured=captured)
            self.assertEqual(len(rows),2);self.assertTrue(proof['terminal_head_verified']);self.assertFalse(proof['genesis_verified'])
            self.assertEqual(last.read_bytes(),before)

    def test_source_corruption_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);last,_=self.create(root);last.write_bytes(last.read_bytes().replace(b'TEST',b'TESX'))
            with self.assertRaisesRegex(ValueError,'checksum'):scan(root,'2026-10-09',lambda r:None)

    def test_missing_partition_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);self.create(root,days=('2026-10-10',))
            with self.assertRaisesRegex(ValueError,'partition_missing'):scan(root,'2026-10-09',lambda r:None)

    def test_rehashed_wrong_terminal_anchor_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);_,x=self.create(root);x['head']['previous_record_sha256']='f'*64;x['head_sha256']=digest(canonical(x['head']))
            with self.assertRaisesRegex(ValueError,'terminal_head'):scan(root,'2026-10-09',lambda r:None,captured=x)

    def test_noncontiguous_segments_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);last,_=self.create(root);previous=root/'date=2026-10-09/segment=000001.jsonl'
            previous.rename(previous.with_name('segment=000002.jsonl'))
            with self.assertRaisesRegex(ValueError,'segment_gap'):scan(root,'2026-10-09',lambda r:None)

    def test_longer_cold_window_requires_explicit_bound(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            self.create(root,days=('2026-10-05','2026-10-06','2026-10-07','2026-10-08','2026-10-09'))
            with self.assertRaisesRegex(ValueError,'cold_day_or_segment_bound'):
                scan(root,'2026-10-05',lambda r:None)
            rows=[];proof=scan(root,'2026-10-05',rows.append,max_days=7)
            self.assertEqual(len(rows),5);self.assertTrue(proof['terminal_head_verified'])

    def test_bound_cannot_be_arbitrarily_widened(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);self.create(root)
            for value in (True,8,-1,7.0):
                with self.assertRaisesRegex(ValueError,'cold_day_bound_invalid'):
                    scan(root,'2026-10-09',lambda r:None,max_days=value)

    def test_explicit_byte_cap_still_enforced(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);self.create(root)
            with self.assertRaisesRegex(ValueError,'cold_byte_bound'):
                scan(root,'2026-10-09',lambda r:None,max_bytes=1)
            for value in (True,0,-1,8*1024**3):
                with self.assertRaisesRegex(ValueError,'cold_byte_bound_invalid'):
                    scan(root,'2026-10-09',lambda r:None,max_bytes=value)


if __name__=='__main__':unittest.main()
