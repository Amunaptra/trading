"""Bounded Public kline socket groups; isolated recovery, unchanged receipts.

No history substitution, HTTP request, strategy decision or financial authority.
The owner still ingests each original observed closed event exactly once.
"""
import asyncio
import json
import time

from .public_5m_feed_v2 import closed_ws_receipt, public_stream_url

SYMBOLS_PER_SOCKET = 30


class PublicSocketShards:
    def __init__(self, symbols, *, connect, clock, pause, stop, on_closed,
                 on_state, audit, counters, idle_seconds):
        if not 1 <= len(symbols) <= 1024 or len(set(symbols)) != len(symbols):
            raise ValueError('public_shard_membership_bound')
        ordered = tuple(symbols)
        self.groups = [ordered[i:i+SYMBOLS_PER_SOCKET]
                       for i in range(0, len(ordered), SYMBOLS_PER_SOCKET)]
        self.states = [dict(connected=False, acknowledged=False, error=None,
                            symbol_count=len(group), max_event_lag_ms=0)
                       for group in self.groups]
        self.connect, self.clock, self.pause, self.stop = connect, clock, pause, stop
        self.on_closed, self.on_state = on_closed, on_state
        self.audit, self.counts, self.idle_seconds = audit, counters, idle_seconds

    def update(self, index, **values):
        self.states[index].update(values)
        self.on_state(self.snapshot())

    def snapshot(self):
        return dict(connection_count=len(self.states),
            connected_count=sum(s['connected'] for s in self.states),
            acknowledged_count=sum(s['acknowledged'] for s in self.states),
            symbols_per_connection_limit=SYMBOLS_PER_SOCKET,
            connections=[dict(index=i, **s) for i, s in enumerate(self.states)])

    async def run(self):
        tasks = [asyncio.create_task(self.run_shard(i, group),
                                    name='coverage-public-shard-'+str(i))
                 for i, group in enumerate(self.groups)]
        try:
            await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def run_shard(self, index, group):
        membership = frozenset(group)
        delay = 1
        while not self.stop.is_set():
            try:
                self.counts['ws_connection_attempts'] += 1
                async with self.connect(public_stream_url(group[0]), open_timeout=8,
                        close_timeout=2, ping_interval=20, ping_timeout=20,
                        max_size=65536, max_queue=128) as socket:
                    self.update(index, connected=True, acknowledged=False)
                    acked, buffered, frames = False, [], 0
                    deadline = time.monotonic()+10
                    await socket.send(json.dumps(dict(method='SUBSCRIBE',
                        params=[s.lower()+'@kline_5m' for s in group], id=1)))
                    self.counts['ws_subscription_chunks_sent'] += 1
                    self.audit('CONNECTION_OPENED', symbols=group, subscription_chunks=1,
                               socket_shard=index)
                    while not self.stop.is_set():
                        timeout = self.idle_seconds if acked else max(.01, deadline-time.monotonic())
                        raw = await asyncio.wait_for(socket.recv(), timeout=timeout)
                        if not acked and time.monotonic() > deadline:
                            raise ValueError('feed_ack_timeout')
                        self.counts['ws_frames'] += 1
                        message = json.loads(raw)
                        if not isinstance(message, dict):
                            raise ValueError('feed_ws_payload_not_object')
                        if 'id' in message:
                            if (type(message['id']) is not int or message['id'] != 1
                                    or message.get('result', 'MISSING') is not None
                                    or 'code' in message):
                                raise ValueError('coverage_full_subscription_ack_invalid')
                            if not acked:
                                acked = True
                                self.update(index, acknowledged=True, error=None)
                                self.audit('SUBSCRIPTION_ACK', subscription_chunks=1, socket_shard=index)
                                for row in buffered:
                                    self.on_closed(row)
                                buffered.clear()
                            continue
                        data = message.get('data', message)
                        if not isinstance(data, dict) or data.get('s') not in membership:
                            raise ValueError('feed_ws_symbol_outside_shard')
                        received = self.clock()
                        row = closed_ws_receipt(message, symbol=data['s'], received_at_ms=received)
                        event = data.get('E')
                        if type(event) is int:
                            state = self.states[index]
                            state['max_event_lag_ms'] = max(state['max_event_lag_ms'], received-event, 0)
                        # Existing owner exposes last observed frames for every symbol.
                        self.on_state(None, symbol=data['s'], received_at_ms=received)
                        if row:
                            if not acked:
                                if len(buffered) >= 2*len(group):
                                    raise ValueError('coverage_full_pre_ack_closed_buffer_bound')
                                buffered.append(row)
                            else:
                                self.on_closed(row)
                                delay = 1
                        frames += 1
                        if frames % 32 == 0:
                            await asyncio.sleep(0)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                if isinstance(exc, RuntimeError):
                    raise
                error = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
                self.update(index, connected=False, acknowledged=False, error=error)
                self.counts['ws_reconnects'] += 1
                close = getattr(exc, 'rcvd', None)
                code = getattr(close, 'code', getattr(exc, 'code', None))
                if type(code) is int:
                    self.counts['ws_close_code_'+str(code)] += 1
                self.audit('CONNECTION_LOST', error_code=error, socket_shard=index,
                           ws_close_code=code if type(code) is int else None)
                await self.pause(delay)
                delay = min(60, delay*2)
            finally:
                self.update(index, connected=False, acknowledged=False)
