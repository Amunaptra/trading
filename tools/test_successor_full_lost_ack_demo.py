"""Discard one actual Demo entry ACK locally; exact-ID recovery, no resubmit."""
import sys
from execution_layer_v4.successor_demo_consumer_v2 import Consumer
from tools import test_successor_br_protection_demo as probe
from tools.test_successor_full_universe_demo import main

class LostAckConsumer(Consumer):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.actual_entry_submit_calls=0;self.local_ack_discards=0
        original=self.gateway.submit_entry
        def submit(request):
            if self.actual_entry_submit_calls:
                raise ValueError('second_actual_entry_post_forbidden_before_transport')
            self.actual_entry_submit_calls+=1
            original(request)  # Actual exchange POST; never called twice.
            self.local_ack_discards+=1
            raise TimeoutError('controlled_local_ack_discard_after_actual_demo_post')
        self.gateway.submit_entry=submit

    def prepare_and_dispatch(self,*args,**kwargs):
        result=super().prepare_and_dispatch(*args,**kwargs)
        result['lost_ack_test_proof']=dict(actual_entry_submit_calls=self.actual_entry_submit_calls,
            local_ack_discards=self.local_ack_discards,write_retry_count=0,
            verification='EXACT_CLIENT_ID_LOOKUP_AND_AUTHENTICATED_FILL_REQUIRED')
        if self.actual_entry_submit_calls!=1 or self.local_ack_discards!=1:
            raise ValueError('single_actual_post_and_local_ack_discard_required')
        return result

if __name__=='__main__':
    probe.Consumer=LostAckConsumer
    sys.argv=[sys.argv[0],'--side','short','--symbol','ETHUSDT','--report',
        '/srv/ai-server/trading/research_lab/reports/successor_full_lost_ack_demo_20261006.json']
    main()
