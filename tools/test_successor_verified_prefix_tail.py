import copy,json,tempfile,unittest
from pathlib import Path
from tools.read_successor_committed_window import canonical,digest
from tools.read_successor_verified_prefix_tail import scan

class TailTests(unittest.TestCase):
    def fixture(self,root):
        directory=root/'date=2026-10-11';directory.mkdir()
        records=[];previous=None
        for symbol in ('X','Y','X'):
            r=dict(kind='LIVE_CLOSED_RECEIPT',symbol=symbol,previous_record_sha256=previous)
            previous=digest(canonical(r));records.append(canonical(dict(r,record_sha256=previous))+b'\n')
        path=directory/'segment=000001.jsonl';raw=b''.join(records);path.write_bytes(raw+b'uncommitted tail')
        first=json.loads(records[0])['record_sha256']
        old=dict(day='2026-10-11',segment=1,segment_bytes=len(records[0]),daily_bytes=len(records[0]),rows=1,previous_record_sha256=first)
        prior=dict(terminal_head_verified=True,captured_head=dict(head=old,head_sha256=digest(canonical(old))),
                   segments=[dict(path='date=2026-10-11/segment=000001.jsonl',committed_bytes=len(records[0]),sha256=digest(records[0]))])
        head=dict(old,segment_bytes=len(raw),daily_bytes=len(raw),rows=3,previous_record_sha256=previous)
        (root/'durable_head.json').write_bytes(canonical(dict(head=head,head_sha256=digest(canonical(head)))))
        return prior,path,records
    def test_selected_old_full_tail_and_live_tail_ignored(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);prior,_,_=self.fixture(root);seen=[]
            proof=scan(root,prior,'2026-10-11',seen.append,{'X'})
            self.assertEqual(len(seen),2);self.assertEqual(proof['tail_rows'],2)
            self.assertTrue(proof['terminal_head_verified'])
            self.assertFalse(proof['fresh_full_old_chain_verification'])
    def test_old_prefix_corruption_aborts(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);prior,path,records=self.fixture(root)
            path.write_bytes(records[0].replace(b'"X"',b'"Z"')+b''.join(records[1:]))
            with self.assertRaises(ValueError):scan(root,prior,'2026-10-11',lambda r:None,{'X'})
    def test_nonselected_tail_corruption_still_aborts(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);prior,path,records=self.fixture(root)
            path.write_bytes(records[0]+records[1].replace(b'"Y"',b'"Z"')+records[2])
            with self.assertRaises(ValueError):scan(root,prior,'2026-10-11',lambda r:None,{'X'})
    def test_wrong_count_and_bound_abort(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);prior,_,_=self.fixture(root)
            bad=copy.deepcopy(prior);bad['captured_head']['head']['rows']=2
            with self.assertRaises(ValueError):scan(root,bad,'2026-10-11',lambda r:None,{'X'})
            with self.assertRaises(ValueError):scan(root,prior,'2026-10-11',lambda r:None,{'X'},max_bytes=1)

if __name__=='__main__':unittest.main()
