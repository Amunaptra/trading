"""Bounded, read-only Demo book stream. Never re-stamp cached prices as fresh."""
from decimal import Decimal, InvalidOperation
from collections import Counter
import json
import threading
import time

from .successor_demo_binding_v2 import ENVIRONMENT

DEMO_STREAM = 'wss://demo-fstream.binance.com/public/stream?streams='
DEMO_SOCKET = 'wss://demo-fstream.binance.com/public/ws'
MAX_SYMBOLS = 1024
SUBSCRIPTION_BATCH_SIZE = 64
CONNECTION_SYMBOL_LIMIT = 30


def exchange_quote_clock(*, event_at_ms, transaction_at_ms, received_at_ms):
    """One clock contract for WS and REST; transport activity is not book age."""
    if any(type(value) is not int for value in (event_at_ms, transaction_at_ms, received_at_ms)):
        raise ValueError('invalid_exchange_quote_clock')
    if event_at_ms > received_at_ms or transaction_at_ms > received_at_ms:
        raise ValueError('future_timestamp')
    if received_at_ms-event_at_ms > 2000:
        raise ValueError('stale_event_timestamp')
    if received_at_ms-transaction_at_ms > 2000:
        raise ValueError('stale_transaction_timestamp')
    return min(event_at_ms, transaction_at_ms, received_at_ms)


class DemoQuotes:
    def __init__(self, symbols, clock=None, evidence=None):
        self.symbols = frozenset(symbols)
        if not 1 <= len(self.symbols) <= MAX_SYMBOLS or any(
                not s.isalnum() or s != s.upper() for s in self.symbols):
            raise ValueError('bounded_demo_quote_membership_required')
        self.clock = clock or (lambda: int(time.time()*1000))
        self.evidence = evidence
        self.evidence_errors = 0
        self.evidence_stream_id = str(id(self))
        self.evidence_generation = 0
        self.condition = threading.Condition()
        self.quotes = {}
        self.connected = False
        self.reconnects = 0
        self.rejected_events = 0
        self.rejection_reasons = Counter()
        self.error_type = None
        self.thread = None
        self.subscription_acknowledged = False
        self.subscription_errors = 0
        self.failed_subscription_batches = 0
        self.error_detail = None
        self.last_disconnect_at_ms = None
        self.last_received_at_ms = None
        self.last_accepted_at_ms = None
        # Full scope is retained, but no single socket must ingest the whole
        # universe. Demo FULL was measured lagging26s and timing out its pong;
        # a60-symbol control passed55s but later accumulated backlog. A30-symbol
        # compressed control stayed fresh for every event in the loaded retest.
        ordered = sorted(self.symbols)
        self.shards = [DemoQuotes(ordered[start:start+CONNECTION_SYMBOL_LIMIT], clock=self.clock, evidence=evidence)
                      for start in range(0, len(ordered), CONNECTION_SYMBOL_LIMIT)] if len(ordered)>64 else []
        self.symbol_shard = {symbol:shard for shard in self.shards for symbol in shard.symbols}

    def start(self):
        if self.thread is None:
            self.thread = threading.Thread(target=self.run, name='successor-demo-quotes', daemon=True)
            self.thread.start()

    def disconnect(self, error_type=None, error_detail=None):
        if self.shards:
            for shard in self.shards:
                shard.disconnect(error_type, error_detail)
            return
        with self.condition:
            self.connected = False
            self.subscription_acknowledged = False
            self.quotes.clear()
            self.error_type = error_type
            self.error_detail = error_detail[:200] if error_detail else None
            self.last_disconnect_at_ms = self.clock()
            self.condition.notify_all()

    def accept(self, event):
        if self.shards:
            shard = self.symbol_shard.get(event.get('s')) if isinstance(event,dict) else None
            return shard.accept(event) if shard is not None else False
        received = self.clock()
        if self.evidence is not None:
            try:self.evidence.offer(event, received, self.evidence_stream_id+':'+str(self.evidence_generation))
            except Exception:self.evidence_errors += 1
        with self.condition:
            self.last_received_at_ms = received
        try:
            symbol = event['s']
            bid, ask = Decimal(event['b']), Decimal(event['a'])
            stamp, update = event['E'], event['u']
            transaction = event.get('T', stamp)
            if (event.get('e') != 'bookTicker' or symbol not in self.symbols
                    or event.get('st', 1) != 1 or not bid.is_finite() or not ask.is_finite()
                    or not 0 < bid <= ask or type(stamp) is not int or type(update) is not int
                    or type(transaction) is not int):
                raise ValueError('invalid_shape_or_book')
            observed = exchange_quote_clock(event_at_ms=stamp, transaction_at_ms=transaction,
                                             received_at_ms=received)
            with self.condition:
                old = self.quotes.get(symbol)
                if not self.connected:raise ValueError('disconnected')
                if old and update==old['update_id']:raise ValueError('duplicate_update')
                if old and (update<old['update_id'] or stamp<old['exchange_event_at_ms']):
                    raise ValueError('reordered_update')
                self.quotes[symbol] = dict(symbol=symbol,market_environment=ENVIRONMENT,ok=True,
                    best_bid=event['b'],best_ask=event['a'],observed_at_ms=observed,
                    exchange_event_at_ms=stamp,received_at_ms=received,update_id=update,
                    quote_transport='DEMO_WEBSOCKET')
                self.last_accepted_at_ms = received
                self.condition.notify_all()
            return True
        except (KeyError, TypeError, InvalidOperation, ValueError) as exc:
            with self.condition:
                self.rejected_events += 1
                reason=str(exc) if isinstance(exc,ValueError) else 'malformed_event'
                if reason not in ('invalid_shape_or_book','future_timestamp','stale_event_timestamp',
                        'stale_transaction_timestamp','disconnected','duplicate_update','reordered_update'):
                    reason='malformed_event'
                self.rejection_reasons[reason]+=1
            return False

    def get(self, symbol, *, not_before_ms=0, deadline_ms=None, max_age_ms=2000):
        if symbol not in self.symbols or not 0 < max_age_ms <= 2000:
            raise ValueError('demo_quote_scope_or_age_invalid')
        if self.shards:
            return self.symbol_shard[symbol].get(symbol, not_before_ms=not_before_ms,
                deadline_ms=deadline_ms, max_age_ms=max_age_ms)
        # A brief wait for a genuinely post-plan exchange event, never a REST
        # stall or signal-deadline extension. Reconnect clears the old generation.
        # Use available original window, not an arbitrary400ms cutoff; preserve
        # 1.5seconds for subsequent settings/account/dispatch work.
        budget=.4 if deadline_ms is None else min(1.5,max(0,(deadline_ms-self.clock()-1500)/1000))
        until = time.monotonic()+budget
        with self.condition:
            while True:
                now = self.clock()
                quote = self.quotes.get(symbol)
                if deadline_ms is not None and now >= deadline_ms:
                    raise ValueError('demo_quote_original_deadline_expired')
                if self.connected and quote and not_before_ms <= quote['observed_at_ms'] <= now:
                    if now-quote['observed_at_ms'] <= max_age_ms:
                        return dict(quote)
                wait = until-time.monotonic()
                if deadline_ms is not None:
                    wait = min(wait, (deadline_ms-now)/1000)
                if wait <= 0:
                    raise ValueError('demo_stream_fresh_post_plan_quote_unavailable')
                self.condition.wait(wait)

    def evidence_status(self):
        try:return self.evidence.status() if self.evidence else None
        except Exception:return dict(error='evidence_status_unavailable',decision_authority='NONE')

    def status(self):
        if self.shards:
            groups = [shard.status() for shard in self.shards]
            reasons = Counter()
            for group in groups:
                reasons.update(group['rejection_reasons'])
            connected_count = sum(group['connected'] for group in groups)
            return dict(connected=connected_count==len(groups),symbol_count=len(self.symbols),
                subscription_acknowledged=all(group['subscription_acknowledged'] for group in groups),
                subscription_errors=sum(group['subscription_errors'] for group in groups),
                failed_subscription_batches=sum(group['failed_subscription_batches'] for group in groups),
                fresh_symbol_count=sum(group['fresh_symbol_count'] for group in groups),
                reconnects=sum(group['reconnects'] for group in groups),
                rejected_events=sum(group['rejected_events'] for group in groups),
                rejection_reasons=dict(reasons),
                error_type=next((group['error_type'] for group in groups if group['error_type']),None),
                connection_count=len(groups),connected_connection_count=connected_count,
                connection_symbol_limit=CONNECTION_SYMBOL_LIMIT, shards=groups,
                price_evidence=self.evidence_status())
        with self.condition:
            now = self.clock()
            return dict(connected=self.connected,symbol_count=len(self.symbols),
                subscription_acknowledged=self.subscription_acknowledged,
                subscription_errors=self.subscription_errors,
                failed_subscription_batches=self.failed_subscription_batches,
                fresh_symbol_count=sum(0 <= now-q['observed_at_ms'] <= 2000 for q in self.quotes.values()),
                reconnects=self.reconnects,rejected_events=self.rejected_events,
                rejection_reasons=dict(self.rejection_reasons),error_type=self.error_type,
                error_detail=self.error_detail,last_disconnect_at_ms=self.last_disconnect_at_ms,
                last_received_at_ms=self.last_received_at_ms,last_accepted_at_ms=self.last_accepted_at_ms,
                evidence_offer_errors=self.evidence_errors,
                price_evidence=self.evidence_status())

    def subscription_messages(self):
        """Bounded control messages; full membership never enters a huge URL."""
        streams = [s.lower()+'@bookTicker' for s in sorted(self.symbols)]
        return [dict(method='SUBSCRIBE',params=streams[start:start+SUBSCRIPTION_BATCH_SIZE],id=index+1)
            for index,start in enumerate(range(0,len(streams),SUBSCRIPTION_BATCH_SIZE))]

    def consume(self, ws, pending):
        self.consume_payload(ws.recv(timeout=30), pending)

    def consume_payload(self, raw, pending):
        payload = json.loads(raw)
        if not isinstance(payload,dict):
            self.accept({})
            return
        if 'id' in payload:
            if payload.get('id') not in pending or payload.get('result','INVALID') is not None:
                with self.condition:
                    self.subscription_errors += 1
                    self.failed_subscription_batches += 1
                    self.error_type = 'DemoSubscriptionRejected'
            pending.discard(payload['id'])
            with self.condition:
                self.subscription_acknowledged = not pending and not self.failed_subscription_batches
            return
        self.accept(payload.get('data', payload))

    def run(self):
        if self.shards:
            import asyncio
            async def group():
                await asyncio.gather(*(shard.run_async() for shard in self.shards))
            asyncio.run(group())
            return
        from websockets.sync.client import connect
        # Existing small membership keeps its proven combined stream URL.
        full = len(self.symbols)>64
        url = DEMO_SOCKET if full else DEMO_STREAM+'/'.join(
            s.lower()+'@bookTicker' for s in sorted(self.symbols))
        delay = 1
        while True:
            try:
                with connect(url,open_timeout=7,ping_interval=20,ping_timeout=20,
                        max_queue=max(32,len(self.symbols))) as ws:
                    with self.condition:
                        self.quotes.clear()
                        self.connected = True
                        self.evidence_generation += 1
                        self.subscription_acknowledged = not full
                        self.failed_subscription_batches = 0
                        self.error_type = None
                        self.error_detail = None
                        self.condition.notify_all()
                    delay = 1
                    pending=set()
                    if full:
                        messages=self.subscription_messages()
                        pending={message['id'] for message in messages}
                        for index,message in enumerate(messages):
                            if index:time.sleep(.25)
                            ws.send(json.dumps(message,separators=(',',':')))
                    while True:
                        try:
                            self.consume(ws,pending)
                        except TimeoutError:
                            # A quiet book is not a broken socket. WebSocket
                            # ping/pong still diagnoses genuine connection loss.
                            continue
            except Exception as exc:
                self.disconnect(type(exc).__name__, str(exc))
                with self.condition:
                    self.reconnects += 1
                time.sleep(delay)
                delay = min(delay*2, 30)

    async def run_async(self):
        """One shared IO loop for FULL sockets, not three threads per socket.

        Each socket owns its reconnect generation. No unbounded event queue:
        latest accepted per-symbol quote is the only decision cache.
        """
        import asyncio
        from websockets.asyncio.client import connect
        url = DEMO_STREAM+'/'.join(s.lower()+'@bookTicker' for s in sorted(self.symbols))
        delay = 1
        while True:
            try:
                async with connect(url,open_timeout=7,ping_interval=20,ping_timeout=20,
                        max_queue=max(32,len(self.symbols))) as ws:
                    with self.condition:
                        self.quotes.clear()
                        self.connected = True
                        self.evidence_generation += 1
                        self.subscription_acknowledged = True
                        self.error_type = None
                        self.error_detail = None
                        self.condition.notify_all()
                    delay = 1
                    async for raw in ws:
                        self.consume_payload(raw,set())
                    raise ConnectionError('DemoWebSocketClosed')
            except Exception as exc:
                self.disconnect(type(exc).__name__,str(exc))
                with self.condition:
                    self.reconnects += 1
                await asyncio.sleep(delay)
                delay = min(delay*2,30)
