import copy
import tempfile
import unittest
from pathlib import Path
from tools.read_successor_verified_prefix_tail import scan
from tools.read_successor_committed_window import canonical,digest


def fixture(root):
    olddir=root/'date=2026-10-11';newdir=root/'date=2026-10-12';olddir.mkdir();newdir.mkdir()
    records=[];previous=None
    for s in ('X','Y','X'):
        r=dict(kind='TEST',symbol=s,previous_record_sha256=previous)
        previous=digest(canonical(r));records.append(canonical(dict(r,record_sha256=previous))+b'\n')
    (olddir/'segment=000001.jsonl').write_bytes(records[0]+records[1])
    (newdir/'segment=000001.jsonl').write_bytes(records[2]+b'uncommitted')
    old=dict(day='2026-10-11',segment=1,segment_bytes=len(records[0]),daily_bytes=len(records[0]),rows=1,
        previous_record_sha256=__import__('json').loads(records[0])['record_sha256'])
    prior=dict(terminal_head_verified=True,captured_head=dict(head=old,head_sha256=digest(canonical(old))),
        segments=[dict(path='date=2026-10-11/segment=000001.jsonl',committed_bytes=len(records[0]),sha256=digest(records[0]))])
    head=dict(day='2026-10-12',segment=1,segment_bytes=len(records[2]),daily_bytes=len(records[2]),rows=3,
        previous_record_sha256=previous)
    (root/'durable_head.json').write_bytes(canonical(dict(head=head,head_sha256=digest(canonical(head)))))
    return prior,records,head


class MidnightTailTests(unittest.TestCase):
    def test_old_suffix_and_new_day_chain_verified_uncommitted_ignored(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);prior,_,_=fixture(root);seen=[]
            r=scan(root,prior,'2026-10-11',seen.append,{'X'})
            self.assertEqual(len(seen),2);self.assertEqual(r['tail_rows'],2)
            self.assertTrue(r['terminal_head_verified'])
            self.assertEqual(len(r['verified_tail_segments']),2)

    def test_nonselected_previous_day_suffix_corruption_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);prior,rs,_=fixture(root)
            (root/'date=2026-10-11/segment=000001.jsonl').write_bytes(rs[0]+rs[1].replace(b'"Y"',b'"Z"'))
            with self.assertRaisesRegex(ValueError,'tail_record_chain'):scan(root,prior,'2026-10-11',lambda r:None,{'X'})

    def test_missing_rollover_partition_and_bad_daily_bytes_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);prior,_,head=fixture(root)
            head['daily_bytes']+=1
            (root/'durable_head.json').write_bytes(canonical(dict(head=head,head_sha256=digest(canonical(head)))))
            with self.assertRaisesRegex(ValueError,'daily_bytes'):scan(root,prior,'2026-10-11',lambda r:None,{'X'})
            with self.assertRaisesRegex(ValueError,'bounded_tail'):scan(root,prior,'2026-10-11',lambda r:None,{'X'},max_rollover_days=0)

    def test_prior_checksum_not_implicitly_trusted(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);prior,_,_=fixture(root);bad=copy.deepcopy(prior)
            bad['captured_head']['head']['rows']+=1
            with self.assertRaisesRegex(ValueError,'prior_head_checksum'):scan(root,bad,'2026-10-11',lambda r:None,{'X'})


if __name__=='__main__':unittest.main()
