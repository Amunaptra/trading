"""Single-writer ownership and reconnecting, bounded MARK_PRICE transport."""
from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path
from urllib.parse import quote


class WriterLock:
    """OS advisory lock; automatically released on process death, never unlink."""
    def __init__(self, path: Path):
        self.path = path
        self.file = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.file = self.path.open('a+b')
        try:
            if os.name == 'nt':
                import msvcrt
                if self.path.stat().st_size == 0:
                    self.file.write(b'0')
                    self.file.flush()
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self.file.close()
            self.file = None
            raise ValueError('forward_writer_already_running') from exc
        return self

    def __exit__(self, *_):
        if self.file is not None:
            self.file.close()
            self.file = None


class MarkStream:
    """One socket survives evaluation cycles; reconnect never fabricates events."""
    def __init__(self, store, *, connect_factory=None, retry_seconds=1, idle_timeout=10):
        self.store = store
        self.connect_factory = connect_factory
        self.retry_seconds = retry_seconds
        self.idle_timeout = idle_timeout
        self.symbols = ()
        self.task = None
        self.events_received = 0
        self.reconnects = 0
        self.error_code = None
        self.last_event_ms = None
        self.ready = asyncio.Event()
        self.socket = None
        self.commands = {}
        self.command_id = 0

    async def subscribe(self, symbols):
        desired = tuple(sorted(set(symbols)))
        if len(desired) > 12:
            raise ValueError('mark_subscription_resource_bound')
        if desired and desired != self.symbols and self.socket is not None and self.task and not self.task.done():
            previous = self.symbols
            # Keep common symbols live; ACKs are read by the SAME receiver.
            # Removed-symbol events in flight are ignored, not reconnect errors.
            self.symbols = desired
            try:
                for method, names in (
                    ('UNSUBSCRIBE', set(previous)-set(desired)),
                    ('SUBSCRIBE', set(desired)-set(previous)),
                ):
                    if names:
                        await self._command(method, names)
            except Exception:
                self.error_code = 'subscription_update_failed'
                await self.close()
                raise
            return
        if desired != self.symbols or (desired and (self.task is None or self.task.done())):
            await self.close()
            self.symbols = desired
            self.ready.clear()
            if desired:
                self.task = asyncio.create_task(self._run())
        if desired:
            await asyncio.wait_for(self.ready.wait(), timeout=15)

    async def _command(self, method, names):
        self.command_id += 1
        identity = self.command_id
        future = asyncio.get_running_loop().create_future()
        self.commands[identity] = future
        try:
            await self.socket.send(json.dumps({'method': method,
                'params': [s.lower()+'@markPrice@1s' for s in sorted(names)], 'id': identity}))
            await asyncio.wait_for(future, timeout=5)
        finally:
            self.commands.pop(identity, None)

    async def close(self):
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
            self.task = None
        self.socket = None
        self.ready.clear()

    async def _run(self):
        factory = self.connect_factory
        if factory is None:
            from websockets.asyncio.client import connect
            factory = connect
        delay = self.retry_seconds
        while True:
            try:
                streams = '/'.join(s.lower() + '@markPrice@1s' for s in self.symbols)
                url = 'wss://fstream.binance.com/market/stream?streams=' + quote(streams, safe='/@')
                async with factory(url, open_timeout=10, close_timeout=1, ping_interval=20, ping_timeout=10,
                                   max_queue=128, max_size=65536) as socket:
                    self.socket = socket
                    while True:
                        raw = await asyncio.wait_for(socket.recv(), timeout=self.idle_timeout)
                        message = json.loads(raw)
                        if 'id' in message and 'e' not in message:
                            waiting = self.commands.get(message['id'])
                            if waiting is not None and not waiting.done():
                                if message.get('result', 'MISSING') is None and 'code' not in message:
                                    waiting.set_result(None)
                                else:
                                    waiting.set_exception(ValueError('subscription_ack_rejected'))
                            continue
                        event = message.get('data', message)
                        if event.get('s') not in self.symbols:
                            continue
                        await asyncio.to_thread(self.store.append_mark, event,
                            received_ms=time.time_ns() // 1_000_000, allowed_symbols=set(self.symbols))
                        self.events_received += 1
                        self.last_event_ms = event['E']
                        self.error_code = None
                        self.ready.set()
                        delay = self.retry_seconds
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.error_code = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
                self.reconnects += 1
                self.ready.clear()
                await asyncio.sleep(delay)
                delay = min(30, delay * 2)
            finally:
                self.socket = None
                for waiting in tuple(self.commands.values()):
                    if not waiting.done():
                        waiting.set_exception(ValueError('subscription_connection_lost'))
