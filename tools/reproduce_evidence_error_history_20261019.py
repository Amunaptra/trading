"""Injected temp-only Linux fixture; never touches production paths or sockets."""
import json
from pathlib import Path
import tempfile
import sys

sys.path.insert(0,'/srv/ai-server/trading')
from execution_layer_v4.src.demo_price_evidence_v1 import PriceEvidence

class Injected(PriceEvidence):
    def __init__(self,root,config):
        super().__init__(root,config);self.refreshes=0;self.snapshots=[]
    def refresh_owners(self,now):
        self.refreshes+=1
        if self.refreshes==1:raise OSError('SYNTHETIC_TRANSIENT_READ_FAILURE')
        self.last_owner_refresh_ms=now
    def capture_existing_marks(self,now):pass
    def publish_status(self):
        self.snapshots.append(self.status())
        if len(self.snapshots)>=3:self.stop_event.set()

with tempfile.TemporaryDirectory(prefix='evidence-error-fixture-') as tmp:
    recorder=Injected(Path(tmp),dict(queue_records=64,segment_bytes=65536,
        total_bytes=1048576,max_owners=10,post_close_ms=86400000))
    recorder.run()
    latest=recorder.snapshots[-1]
    assert latest['counters']['writer_errors']==1 and latest['error'] is None
    assert 'last_error' not in latest and 'last_error_at_ms' not in latest
    assert not list(recorder.destination.glob('*.jsonl'))
    result=dict(reproduced=True,fixture_only=True,initial_error=recorder.snapshots[0]['error'],
        recovered_status_error=latest['error'],writer_errors=latest['counters']['writer_errors'],
        past_error_reason_retained_in_latest_status=False,
        production_error_cause_identified=False,exchange_requests=0,production_changes=0)
    print(json.dumps(result))
