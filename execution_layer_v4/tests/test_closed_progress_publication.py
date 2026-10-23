"""A slow read cannot hold already verified unrelated closes behind a barrier."""
from contextlib import ExitStack
from copy import deepcopy
import json
from pathlib import Path
import tempfile
from threading import Event, get_ident
import unittest
from unittest.mock import patch

from execution_layer_v4 import sync_closed_trades_once as m
from execution_layer_v4.tests import test_closed_parallel_reads as fixtures


class CloseProgressTests(unittest.TestCase):
    def projection(self,client,callback,records=None):
        metrics={}
        with ExitStack() as stack:
            for name,value in [('read_jsonl_tail',records or fixtures.intents(3)),
                               ('load_cpc_runtime_intents',[]),('actual_submit_bounds',{}),
                               ('BinanceClient',client),('utc_now','fixed')]:
                stack.enter_context(patch.object(m,name,return_value=value))
            rows=m.build_closed_rows(dict(runtime_dir='/unused'),known_closed_plan_hashes=set(),
                prioritize_new_successor_closes=True,successor_only=True,read_metrics=metrics,
                on_verified_rows=callback)
        return rows,metrics

    def test_fast_closes_publish_before_first_slow_job_finishes_on_main_thread(self):
        release=Event();main_thread=get_ident();published=[]
        class SlowClient(fixtures.ReadClient):
            def user_trades(self,symbol,limit):
                if symbol=='C2USDT' and not release.wait(2):
                    raise TimeoutError('callback_was_blocked_by_first_future')
                return super().user_trades(symbol,limit)
        def publish(rows):
            self.assertEqual(get_ident(),main_thread)
            published.extend(rows)
            if any(r['symbol']!='C2USDT' for r in rows):release.set()
        rows,metrics=self.projection(SlowClient(),publish,records=list(reversed(fixtures.intents(3))))
        self.assertTrue(release.is_set())
        self.assertEqual(len(rows),3)
        self.assertEqual({r['id'] for r in published},{r['id'] for r in rows})
        self.assertEqual(metrics['worker_failures'],[])

    def test_callback_rows_and_final_rows_match_default_full_financial_projection(self):
        original,_=self.projection(fixtures.ReadClient(),None)
        batches=[];actual,metrics=self.projection(fixtures.ReadClient(),batches.append)
        self.assertEqual(actual,original)
        # Publication batches arrive in completion order; financial payloads
        # must match exactly, but equal-time rows need not share arrival order.
        published=m.deduplicate_closed_rows([r for b in batches for r in b])
        self.assertEqual(sorted(published,key=lambda row:row['id']),sorted(original,key=lambda row:row['id']))
        self.assertEqual(metrics['get_calls'],9)

    def test_open_partial_and_failed_workers_never_publish_unverified_rows(self):
        client=fixtures.ReadClient();client.open_symbols={'C0USDT'};client.partial_symbols={'C1USDT'}
        batches=[];rows,_=self.projection(client,batches.append)
        self.assertEqual({r['symbol'] for r in rows},{'C2USDT'})
        self.assertEqual({r['symbol'] for b in batches for r in b},{'C2USDT'})

    def test_publication_failure_is_not_silently_accepted(self):
        def fail(rows):raise OSError('controlled publication failure')
        with self.assertRaisesRegex(OSError,'controlled'):
            self.projection(fixtures.ReadClient(),fail)

    def publisher(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        root=Path(tmp.name);runtime=root/'execution_layer_v4/runtime';runtime.mkdir(parents=True)
        old=dict(id='old',symbol='OLD',closed_at='2026-10-01T00:00:00Z',updated_at='original',
                 side='long',qty='1',entry_price='1',last_price='1',outcome='stop')
        return m.CloseProgressPublisher(root,runtime,[old]),old

    def prepare(self,root,old,fresh):
        return m.stamp_new_close_publication(m.merge_closed_rows(old,fresh),fresh,old)

    def test_finalization_keeps_first_publication_times_and_old_history(self):
        publisher,old=self.publisher()
        row=dict(id='new',symbol='NEW',closed_at='2026-10-02T00:00:00Z',updated_at='projected',
                 side='long',qty='1',entry_price='1',last_price='2',outcome='tp1')
        with patch.object(m,'prepare_close_publication',side_effect=self.prepare),\
             patch.object(m,'materialize_close_progress',return_value=dict(status='ok',parity={'full':True})),\
             patch.object(m,'utc_now',return_value='first-publication'):
            publisher.publish([deepcopy(row)])
        with patch.object(m,'prepare_close_publication',side_effect=self.prepare),\
             patch.object(m,'utc_now',return_value='slow-finalization'):
            final=publisher.finalize([old],[row])
        new=next(r for r in final if r['id']=='new')
        self.assertEqual(new['updated_at'],'first-publication')
        self.assertEqual(new['projection_completed_at'],'projected')
        self.assertEqual(next(r for r in final if r['id']=='old')['updated_at'],'original')
        self.assertEqual(publisher.batches,1)

    def test_db_failure_propagates_and_keeps_recoverable_ledger(self):
        publisher,_=self.publisher()
        row=dict(id='new',symbol='NEW',closed_at='2026-10-02T00:00:00Z')
        with patch.object(m,'prepare_close_publication',side_effect=self.prepare),\
             patch.object(m,'materialize_close_progress',side_effect=OSError('controlled DB failure')):
            with self.assertRaisesRegex(OSError,'controlled DB'):
                publisher.publish([row])
        saved=m.read_jsonl(publisher.runtime/'closed_trades.jsonl')
        self.assertTrue(any(r['id']=='new' for r in saved))
        self.assertEqual(publisher.batches,0)

    def test_false_or_missing_db_parity_is_not_publication_success(self):
        for result in (dict(status='ok',parity={}),dict(status='ok',parity={'full':False}),dict(status='bad')):
            publisher,_=self.publisher()
            with patch.object(m,'prepare_close_publication',side_effect=self.prepare),\
                 patch.object(m,'materialize_close_progress',return_value=result):
                with self.assertRaisesRegex(ValueError,'parity'):
                    publisher.publish([dict(id='new',symbol='NEW')])
            self.assertEqual(publisher.batches,0)

    def test_multiple_batches_keep_all_prior_confirmed_rows(self):
        publisher,_=self.publisher()
        with patch.object(m,'prepare_close_publication',side_effect=self.prepare),\
             patch.object(m,'materialize_close_progress',return_value=dict(status='ok',parity={'full':True})):
            publisher.publish([dict(id='a',symbol='AAA',closed_at='2026-10-02')])
            publisher.publish([dict(id='b',symbol='BBB',closed_at='2026-10-03')])
        self.assertEqual({r['id'] for r in publisher.rows},{'old','a','b'})
        self.assertEqual(publisher.batches,2)


if __name__=='__main__':unittest.main()
