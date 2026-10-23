import asyncio
from collections import Counter
import json
import unittest

from research_lab.cpc_successor_v1.public_socket_shards_v2 import PublicSocketShards


class Socket:
    def __init__(self):
        self.queue = asyncio.Queue()
        self.sent = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def send(self, raw):
        self.sent.append(json.loads(raw))

    async def recv(self):
        item = await self.queue.get()
        if isinstance(item, Exception):
            raise item
        return json.dumps(item)


async def until(condition):
    for _ in range(200):
        if condition():
            return
        await asyncio.sleep(.001)
    raise AssertionError('condition not reached')


class ShardTests(unittest.IsolatedAsyncioTestCase):
    def make(self, count=61):
        sockets, states, rows, audits = [], [], [], []
        def connect(*args, **kwargs):
            sock = Socket()
            sockets.append(sock)
            return sock
        stop = asyncio.Event()
        async def pause(delay):
            await stop.wait()  # Explicit test control of recovery.
        owner = PublicSocketShards(['P%04dUSDT' % i for i in range(count)],
            connect=connect, clock=lambda:300001, pause=pause, stop=stop,
            on_closed=rows.append, on_state=lambda value, **kw:states.append((value, kw)),
            audit=lambda kind, **kw:audits.append((kind, kw)), counters=Counter(), idle_seconds=20)
        return owner, sockets, states, rows, audits

    async def cancel(self, task):
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    def test_entire_universe_exact_once_bounded_groups(self):
        owner, *_ = self.make(1024)
        flattened = [s for group in owner.groups for s in group]
        self.assertEqual(len(owner.groups), 35)
        self.assertEqual(len(flattened), len(set(flattened)))
        self.assertEqual(len(flattened), 1024)
        self.assertTrue(all(len(group)<=30 for group in owner.groups))

    def test_membership_bounds(self):
        for count in (0, 1025):
            with self.assertRaisesRegex(ValueError, 'membership_bound'):
                self.make(count)

    async def test_one_subscription_per_group_all_ack_required(self):
        owner, sockets, states, *_ = self.make()
        task = asyncio.create_task(owner.run())
        try:
            await until(lambda:len(sockets)==3 and all(s.sent for s in sockets))
            self.assertEqual(sum(len(s.sent[0]['params']) for s in sockets),61)
            for sock in sockets[:2]:
                await sock.queue.put(dict(id=1, result=None))
            await until(lambda:owner.snapshot()['acknowledged_count']==2)
            self.assertEqual(owner.snapshot()['connected_count'],3)
            await sockets[2].queue.put(dict(id=1,result=None))
            await until(lambda:owner.snapshot()['acknowledged_count']==3)
        finally:
            await self.cancel(task)
        self.assertEqual(owner.snapshot()['connected_count'],0)

    async def test_unknown_ack_isolates_only_failed_group(self):
        owner, sockets, _, _, audits = self.make()
        task = asyncio.create_task(owner.run())
        try:
            await until(lambda:len(sockets)==3)
            await sockets[0].queue.put(dict(id=999,result=None))
            for sock in sockets[1:]:
                await sock.queue.put(dict(id=1,result=None))
            await until(lambda:owner.snapshot()['acknowledged_count']==2)
            self.assertEqual(owner.counts['ws_reconnects'],1)
            self.assertEqual(owner.states[0]['error'],'coverage_full_subscription_ack_invalid')
            self.assertEqual(owner.snapshot()['connected_count'],2)
            self.assertTrue(any(row[0]=='CONNECTION_LOST' for row in audits))
        finally:
            await self.cancel(task)

    async def test_wrong_shard_symbol_never_reaches_owner(self):
        owner, sockets, _, rows, _ = self.make()
        task = asyncio.create_task(owner.run())
        try:
            await until(lambda:len(sockets)==3)
            await sockets[0].queue.put(dict(id=1,result=None))
            await sockets[0].queue.put(dict(s=owner.groups[1][0]))
            await until(lambda:owner.counts['ws_reconnects']==1)
            self.assertEqual(owner.states[0]['error'],'feed_ws_symbol_outside_shard')
            self.assertFalse(rows)
        finally:
            await self.cancel(task)

    async def test_failed_group_recovers_without_restarting_healthy_groups(self):
        owner, sockets, *_ = self.make()
        async def fast_pause(delay):
            await asyncio.sleep(.001)
        owner.pause = fast_pause
        task = asyncio.create_task(owner.run())
        try:
            await until(lambda:len(sockets)==3)
            for sock in sockets:
                await sock.queue.put(dict(id=1,result=None))
            await until(lambda:owner.snapshot()['acknowledged_count']==3)
            await sockets[0].queue.put(OSError('disconnected'))
            await until(lambda:len(sockets)==4)
            self.assertEqual(owner.snapshot()['acknowledged_count'],2)
            await sockets[3].queue.put(dict(id=1,result=None))
            await until(lambda:owner.snapshot()['acknowledged_count']==3)
            self.assertIsNone(owner.states[0]['error'])
            self.assertEqual(sockets[3].sent[0]['params'],sockets[0].sent[0]['params'])
            self.assertEqual(owner.counts['ws_connection_attempts'],4)
        finally:
            await self.cancel(task)

    async def test_pre_ack_buffer_bounded_and_never_admitted_on_failure(self):
        from research_lab.cpc_successor_v1.tests.test_coverage_worker_v2 import FakeSocket
        owner, sockets, _, rows, _ = self.make(1)
        owner.clock = lambda:__import__('json').loads(FakeSocket.frame('P0000USDT'))['E']
        task = asyncio.create_task(owner.run())
        try:
            await until(lambda:len(sockets)==1)
            frame=json.loads(FakeSocket.frame('P0000USDT'))
            for _ in range(3):
                await sockets[0].queue.put(frame)
            await until(lambda:owner.counts['ws_reconnects']==1)
            self.assertEqual(owner.states[0]['error'],'coverage_full_pre_ack_closed_buffer_bound')
            self.assertFalse(rows)
        finally:
            await self.cancel(task)

    async def test_fatal_runtime_error_cancels_all_groups(self):
        owner, sockets, *_ = self.make()
        task = asyncio.create_task(owner.run())
        await until(lambda:len(sockets)==3)
        await sockets[0].queue.put(RuntimeError('fatal owner invariant'))
        with self.assertRaisesRegex(RuntimeError,'fatal owner'):
            await task
        self.assertEqual(owner.snapshot()['connected_count'],0)

    async def test_malformed_payload_quarantined_without_financial_calls(self):
        owner, sockets, _, rows, _ = self.make(1)
        task = asyncio.create_task(owner.run())
        try:
            await until(lambda:len(sockets)==1)
            await sockets[0].queue.put([])
            await until(lambda:owner.counts['ws_reconnects']==1)
            self.assertEqual(owner.states[0]['error'],'feed_ws_payload_not_object')
            self.assertFalse(rows)
        finally:
            await self.cancel(task)
