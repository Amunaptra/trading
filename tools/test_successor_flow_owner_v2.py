import asyncio
import base64
import copy
import json
import gzip
import hashlib
from pathlib import Path
import tempfile
import time
import unittest

from research_lab.cpc_successor_v1.aggressor_flow_observations_v2 import (
    KEY, attach_flow, retain_observations, work_flow_evidence,archive_work_observations,replay_work_archive)
from research_lab.cpc_successor_v1.entry_admission_v2 import evaluate_closed_work
from research_lab.cpc_successor_v1.tests.test_entry_admission_v2 import prepared
from research_lab.cpc_successor_v1.tests import test_coverage_worker_v2 as fixture
from research_lab.cpc_successor_v1.history_checkpoint_v2 import save_checkpoint,read_checkpoint

RAW=dict(base_volume='10',quote_volume='1000',taker_buy_base='6',taker_buy_quote='600',trade_count=10)


def with_flow(row, raw=RAW, delay=0):
    return attach_flow(dict(row,received_at_ms=row['received_at_ms']+delay),raw)


class OwnerTests(unittest.TestCase):
    def test_both_side_native_work_decisions_exact_with_and_without_flow(self):
        for side in ('long','short'):
            plain,args,row=prepared(side);rich,_,_=prepared(side)
            plain.ingest(row,as_of_ms=args['as_of_ms'])
            rich.ingest(with_flow(row),as_of_ms=args['as_of_ms'])
            a,b=[core.take_batch(as_of_ms=args['as_of_ms'])[0] for core in (plain,rich)]
            self.assertEqual(a['source'],b['source'])
            kwargs=dict(structures={side:args['structure']},barriers={side:args['barriers']},
                policy=args['policy'],as_of_ms=args['as_of_ms'],max_close_delay_ms=1000)
            self.assertEqual(evaluate_closed_work(a,**kwargs),evaluate_closed_work(b,**kwargs))
            evidence=work_flow_evidence(b,as_of_ms=args['as_of_ms'],max_close_delay_ms=1000)
            self.assertEqual('OK',evidence['bars'][-1]['quality'])
            self.assertEqual(b['source']['source_evidence_id'],evidence['price_evidence_id'])

    def test_later_complete_duplicate_own_clock_no_second_work(self):
        core,args,row=prepared();first=with_flow(row,{name:None for name in RAW})
        core.ingest(first,as_of_ms=args['as_of_ms'])
        later=with_flow(row,delay=10)
        self.assertEqual('DUPLICATE',core.ingest(later,as_of_ms=args['as_of_ms'])['status'])
        work=core.take_batch(as_of_ms=args['as_of_ms'])[0]
        self.assertEqual(row['received_at_ms'],work['source']['latest_received_at_ms'])
        self.assertEqual('MISSING',work_flow_evidence(work,as_of_ms=row['received_at_ms'],max_close_delay_ms=1000)['bars'][-1]['quality'])
        last=work_flow_evidence(work,as_of_ms=args['as_of_ms'],max_close_delay_ms=1000)['bars'][-1]
        self.assertEqual(later['received_at_ms'],last['observed_at_ms'])
        self.assertEqual([],core.take_batch(as_of_ms=args['as_of_ms']))

    def test_rest_repair_keeps_original_price_and_late_flow_clock(self):
        core,args,row=prepared();core.ingest(row,as_of_ms=args['as_of_ms'])
        history=list(core._bars['AAAUSDT'].values())
        at=args['as_of_ms']
        repair=[with_flow(dict(r,receipt_origin='REST_BOOTSTRAP_OBSERVED_NOW_NOT_HISTORICAL_RECEIPT',
                    received_at_ms=at,event_time_ms=at)) for r in history]
        core.seed('AAAUSDT',repair,as_of_ms=at)
        self.assertEqual([],core.take_batch(as_of_ms=at))  # repair never schedules
        cached=core._bars['AAAUSDT'][row['close_time']]
        self.assertEqual(row['received_at_ms'],cached['received_at_ms'])
        self.assertEqual(at,cached[KEY][0]['observed_at_ms'])

    def test_many_duplicates_bounded_and_conflict_never_replaced(self):
        core,args,row=prepared()
        core.ingest(with_flow(row,{name:None for name in RAW}),as_of_ms=args['as_of_ms'])
        for index in range(1,60):
            raw=dict(RAW,taker_buy_base='7' if index>1 else '6',taker_buy_quote='700' if index>1 else '600')
            core.ingest(with_flow(row,raw,delay=index),as_of_ms=args['as_of_ms'])
        cached=core._bars['AAAUSDT'][row['close_time']]
        self.assertEqual(3,len(cached[KEY]))
        work=core.take_batch(as_of_ms=args['as_of_ms'])[0]
        last=work_flow_evidence(work,as_of_ms=args['as_of_ms'],max_close_delay_ms=1000)['bars'][-1]
        self.assertEqual('CONFLICT',last['quality'])
        self.assertEqual(row['received_at_ms']+2,last['observed_at_ms'])

    def test_observation_count_and_tampering_rejected(self):
        core,args,row=prepared();rich=with_flow(row)
        for key,value in (('observed_at_ms',row['close_time']),('values',{}),('execution_authority','V4')):
            bad=copy.deepcopy(rich);bad['aggressor_flow'][key]=value
            with self.assertRaises(ValueError):retain_observations(bad)
        bad=dict(row,**{KEY:[rich['aggressor_flow']]*4})
        with self.assertRaisesRegex(ValueError,'count_bound'):retain_observations(bad)

    def test_hot_archive_cold_replay_exact_and_bad_content_rejected(self):
        core,args,row=prepared();core.ingest(with_flow(row),as_of_ms=args['as_of_ms'])
        work=core.take_batch(as_of_ms=args['as_of_ms'])[0]
        archive=archive_work_observations(work,as_of_ms=args['as_of_ms'],max_close_delay_ms=1000)
        expected=work_flow_evidence(work,as_of_ms=args['as_of_ms'],max_close_delay_ms=1000)
        self.assertEqual(expected,replay_work_archive(archive))
        bad=dict(archive,raw_sha256='0'*64)
        with self.assertRaisesRegex(ValueError,'identity'):replay_work_archive(bad)

    def test_price_checkpoint_restart_is_explicit_missing_flow_not_replayed_signal(self):
        from research_lab.cpc_successor_v1.tests import test_history_checkpoint_v2 as checkpoint
        from research_lab.cpc_successor_v1.entry_admission_v2 import ClosedBarAdmission,AdmissionBounds
        core=ClosedBarAdmission(('AAAUSDT',),AdmissionBounds())
        rows=[with_flow(row) for row in checkpoint.history()]
        core.seed('AAAUSDT',rows,as_of_ms=checkpoint.NOW)
        self.assertTrue(all(KEY in row for row in core._bars['AAAUSDT'].values()))
        contract=dict(saved_at_ms=checkpoint.NOW,membership_sha256='a'*64,
            entry_policy_sha256='b'*64,feed_policy_sha256='c'*64,retained_bars=24)
        histories=core.export_history()
        self.assertEqual(24,len(histories['AAAUSDT']))
        self.assertTrue(all(KEY not in row for row in histories['AAAUSDT']))
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'checkpoint.json';save_checkpoint(path,histories,**contract)
            read=dict(contract);read['as_of_ms']=read.pop('saved_at_ms')
            restored=read_checkpoint(path,**read)
        target=ClosedBarAdmission(('AAAUSDT',),AdmissionBounds(max_close_delay_ms=1000))
        status=target.restore_history(restored['histories'],as_of_ms=checkpoint.NOW)
        self.assertEqual(['AAAUSDT'],status['restored_symbols'])
        self.assertEqual(histories,target.export_history())
        self.assertEqual([],target.take_batch(as_of_ms=checkpoint.NOW))


class WorkerTests(unittest.IsolatedAsyncioTestCase):
    async def test_existing_worker_archives_flow_without_changing_market_jobs(self):
        with tempfile.TemporaryDirectory() as root:
            worker,at=fixture.make_worker(root)
            symbol=fixture.SYMBOLS[0]
            worker.contexts[(symbol,fixture.inputs()['structure']['decision_time'])]=fixture.context(symbol)
            row=with_flow(fixture.fixture_rows(symbol)[1])
            worker.process_closed(row)
            task=asyncio.create_task(worker.pattern_loop())
            try:
                await fixture.eventually(lambda:symbol in worker.last_results)
                audit=[json.loads(item[0]) for item in list(worker.audit_queue.queue._queue)]
                pattern=next(item for item in audit if item['kind']=='PATTERN_EVALUATION')
                archive=pattern['aggressor_flow_evidence']
                raw=gzip.decompress(base64.b64decode(archive['gzip_base64']))
                self.assertEqual(hashlib.sha256(raw).hexdigest(),archive['raw_sha256'])
                flow=replay_work_archive(archive)
                self.assertEqual('OK',flow['bars'][-1]['quality'])
                self.assertEqual(row['received_at_ms'],flow['bars'][-1]['observed_at_ms'])
                self.assertIn(symbol,worker.jobs)
                self.assertNotIn('aggressor_flow_evidence',worker.jobs[symbol])
                self.assertNotIn('aggressor_flow_evidence',worker.last_results[symbol])
                self.assertEqual(1,worker.counts['flow_work_evidence_recorded'])
            finally:
                task.cancel();await asyncio.gather(task,return_exceptions=True);fixture.release(worker)


if __name__=='__main__':unittest.main()
