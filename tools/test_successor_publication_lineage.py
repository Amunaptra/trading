import copy,hashlib,json,tempfile,unittest
from pathlib import Path
from tools.audit_successor_publication_lineage import analyze,canonical,extract

class PublicationTests(unittest.TestCase):
    def fixture(self,kind,**extra):
        c=dict(candidate_id='c',symbol='X',side='long',close_time=100,
               versions=dict(entry_policy_sha256='v'),
               market_results=[dict(join=dict(evidence_id='j',status='ENTRY_MARKET_WINDOW_OBSERVED'))])
        owners=dict(rows=[dict(candidate='c',ownership=dict(quality='NO_DURABLE_RESERVATION_OBSERVED'))])
        e=dict(kind=kind,recorded_at_ms=200,entry_policy_sha256='v',**extra)
        return c,owners,dict(events=[dict(event=e)])
    def test_exact_publication(self):
        c,o,m=self.fixture('SIGNAL_PLAN_PUBLICATION',plan_ids=['c'],published_at_ms=150)
        r=analyze([c],o,m)['rows'][0]
        self.assertEqual(r['publication'],'PRESENT_IN_PUBLISHED_SNAPSHOT')
        self.assertEqual(r['consumer_pre_reservation_reason'],'UNKNOWN_NOT_HISTORICALLY_JOURNALED')
    def test_draft_exact_join(self):
        c,o,m=self.fixture('SIGNAL_PLAN_DRAFT_REJECTED',join_evidence_id='j',reason='expired')
        self.assertEqual(analyze([c],o,m)['rows'][0]['publication'],'DRAFT_REJECTION_RECORDED')
        m['events'][0]['event']['join_evidence_id']='other'
        self.assertEqual(analyze([c],o,m)['rows'][0]['evidence'],[])
    def test_failure_exact_candidate(self):
        c,o,m=self.fixture('SIGNAL_PLAN_PUBLICATION_FAILED',candidate_ids=['c'])
        self.assertEqual(analyze([c],o,m)['rows'][0]['publication'],'PUBLICATION_FAILURE_RECORDED')
    def test_expiry_count_not_candidate(self):
        c,o,m=self.fixture('SIGNAL_PLAN_PUBLICATION',plan_ids=[],published_at_ms=150,expired_before_write=3)
        r=analyze([c],o,m)
        self.assertEqual(r['aggregate_expired_before_write'],3)
        self.assertEqual(r['rows'][0]['publication'],'NO_CANDIDATE_SPECIFIC_PUBLICATION_EVIDENCE')
    def test_version_and_clock(self):
        c,o,m=self.fixture('SIGNAL_PLAN_PUBLICATION',plan_ids=['c'],published_at_ms=150)
        bad=copy.deepcopy(m);bad['events'][0]['event']['entry_policy_sha256']='bad'
        with self.assertRaises(ValueError):analyze([c],o,bad)
        m['events'][0]['event']['published_at_ms']=15100
        with self.assertRaises(ValueError):analyze([c],o,m)
    def test_prefix_only_and_checksum(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);name='date=2026-10-11/segment=000001.jsonl'
            path=root/name;path.parent.mkdir()
            e=dict(kind='SIGNAL_PLAN_PUBLICATION',previous_record_sha256=None)
            e['record_sha256']=hashlib.sha256(canonical(e)).hexdigest()
            raw=canonical(e)+b'\n';path.write_bytes(raw+b'ignored_live_tail')
            proof=dict(terminal_head_verified=True,scanned_bytes=len(raw),scanned_rows=1,
                       segments=[dict(path=name,committed_bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())])
            self.assertEqual(len(extract(root,proof)['events']),1)
            proof['segments'][0]['sha256']='bad'
            with self.assertRaises(ValueError):extract(root,proof)
    def test_record_seal_and_torn_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);name='date=2026-10-11/segment=000001.jsonl'
            path=root/name;path.parent.mkdir()
            raw=canonical(dict(kind='SIGNAL_PLAN_PUBLICATION',record_sha256='bad'))+b'\n'
            path.write_bytes(raw)
            proof=dict(terminal_head_verified=True,scanned_bytes=len(raw),scanned_rows=1,
                       segments=[dict(path=name,committed_bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())])
            with self.assertRaises(ValueError):extract(root,proof)

if __name__=='__main__':unittest.main()
