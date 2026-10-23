"""Durable, transactional successor capacity. NOT an exchange dispatcher.

One SQLite file on the same local dataset: BEGIN IMMEDIATE + synchronous FULL.
Active index is bounded by 10, historical tombstones prevent same-close replay.
All future entry writes must additionally use the EXISTING V4 manager lock;
this ledger cannot constrain unrelated/manual exchange writers on its own.
"""
import json
from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
import time
import secrets
from threading import Lock, RLock
from weakref import WeakValueDictionary

from research_lab.cpc_successor_v1.signal_plan_v2 import clock, decimal, digest, validate_signal_plan
from .successor_operator_limits_v2 import validate_limits
from .successor_allocation_v2 import account_facts
from .successor_demo_binding_v2 import ENVIRONMENT, original_quote_deadline

ACTIVE = ('RESERVED', 'SUBMITTING', 'OUTCOME_UNKNOWN', 'FILLED')
_TRANSACTION_LOCKS = WeakValueDictionary()
_TRANSACTION_LOCKS_GUARD = Lock()


def transaction_lock(path):
    # SQLite already serializes these writers. Queue same-process callers
    # BEFORE opening connections, rather than exhausting each caller's 2s
    # SQLite busy timeout. Cross-process locking and FULL durability remain.
    key=str(path.resolve())
    with _TRANSACTION_LOCKS_GUARD:
        lock=_TRANSACTION_LOCKS.get(key)
        if lock is None:
            lock=RLock();_TRANSACTION_LOCKS[key]=lock
        return lock


class SuccessorReservations:
    def __init__(self, path):
        self.path = Path(path)
        self._write_lock = transaction_lock(self.path)
        # Alive first-claim witnesses are intentionally never persisted. A new
        # process cannot infer "not sent" from an ambiguous durable claim.
        self._unsent_claims = {}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.is_file():
            # Existing owners must not each rewrite unchanged schema/version.
            # This otherwise adds a FULL-fsync writer ahead of every actual
            # reservation and can starve concurrent writers on the NAS.
            with closing(sqlite3.connect('file:' + self.path.as_posix() + '?mode=ro', uri=True, timeout=2)) as db:
                version = db.execute('PRAGMA user_version').fetchone()[0]
                if version == 2:
                    columns = [r[1] for r in db.execute('PRAGMA table_info(reservations)')]
                    indexes = {r[1] for r in db.execute('PRAGMA index_list(reservations)')}
                    if columns != ['candidate','plan_hash','symbol','state','expires','payload'] or 'reservation_active' not in indexes:
                        raise ValueError('reservation_database_shape_invalid')
                    return
        with self._transaction() as db:
            version = db.execute('PRAGMA user_version').fetchone()[0]
            if version not in (0, 2):
                raise ValueError('reservation_database_schema_unsupported')
            db.execute('CREATE TABLE IF NOT EXISTS reservations ('
                'candidate TEXT PRIMARY KEY, plan_hash TEXT NOT NULL, '
                'symbol TEXT NOT NULL, state TEXT NOT NULL, expires INTEGER NOT NULL, '
                'payload TEXT NOT NULL)')
            db.execute('CREATE INDEX IF NOT EXISTS reservation_active ON reservations(state, expires)')
            if [r['name'] for r in db.execute('PRAGMA table_info(reservations)')] != [
                    'candidate','plan_hash','symbol','state','expires','payload']:
                raise ValueError('reservation_database_shape_invalid')
            db.execute('PRAGMA user_version=2')

    @contextmanager
    def _transaction(self):
        with self._write_lock:
            with self._sqlite_transaction() as db:
                yield db

    @contextmanager
    def _sqlite_transaction(self):
        db = sqlite3.connect(self.path, timeout=2, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            # DELETE journal avoids assumptions about shared filesystem WAL.
            db.execute('PRAGMA journal_mode=DELETE')
            db.execute('PRAGMA synchronous=FULL')
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.execute('COMMIT')
        except BaseException:
            if db.in_transaction:
                db.execute('ROLLBACK')
            raise
        finally:
            db.close()

    def reserve(self, *, signal_plan, prepared, limits, account, now_ms):
        """Commit capacity BEFORE submit. Return fixed binding on duplicate.

        Does not grant submit authority. Returned reference replaces only the
        preparation reference; quantities, leverage and SL/TP stay immutable.
        """
        try:
            validate_limits(limits)
            now = clock(now_ms)
            errors = validate_signal_plan(signal_plan, now_ms=now)
            if errors:
                raise ValueError(errors[0])
            occupied, available = account_facts(account, now, not_before_ms=signal_plan['prepared_at_ms'])
            if prepared.get('status') != 'ALLOCATION_BINDING_PREPARED' or prepared.get('executable') is not False:
                raise ValueError('prepared_allocation_binding_required')
            allocation, binding = prepared['allocation'], prepared['binding']
            # New reservations must retain the exact quote lifetime. Positive
            # historical fills remain recoverable without this additive field.
            original_quote_deadline(binding)
            for obj, hash_key in ((allocation, 'allocation_hash'), (binding, 'binding_hash')):
                if (obj.get(hash_key) != digest({k:v for k,v in obj.items() if k != hash_key})
                        or obj.get('environment') != ENVIRONMENT
                        or obj.get('signal_plan_hash') != signal_plan['plan_hash']
                        or obj.get('candidate_id') != signal_plan['candidate_id']):
                    raise ValueError('prepared_identity_or_hash_invalid')
            if (allocation['operator_limits_hash'] != digest(limits)
                    or binding.get('orders_enabled') is not False
                    or binding.get('execution_authority') != 'NONE'
                    or allocation['entry_request_hash'] != digest(binding['entry_request'])
                    or not 0 <= now-clock(allocation['observed_at_ms']) <= 2000
                    or binding['expires_at_ms'] != signal_plan['expires_at_ms']):
                raise ValueError('prepared_policy_clock_or_request_mismatch')
            candidate, symbol = signal_plan['candidate_id'], signal_plan['symbol']
            if allocation['symbol'] != symbol or allocation['side'] != signal_plan['side']:
                raise ValueError('allocation_symbol_side_mismatch')
            leverage = allocation['leverage']
            cap = decimal(allocation['max_notional_usdt'], 'cap')
            hold = decimal(allocation['collateral_hold_usdt'], 'hold')
            if (type(leverage) is not int or not 5 <= leverage <= 20 or cap > 100
                    or binding['margin_request'] != {'leverage': leverage, 'margin_type': 'ISOLATED'}
                    or binding['protection_spec']['stop_price'] != signal_plan['stop_price']
                    or binding['protection_spec']['target_price'] != signal_plan['target_price']):
                raise ValueError('allocation_limits_or_geometry_invalid')
            request = binding['entry_request']
            qty = decimal(request['quantity'], 'qty')
            price = decimal(request['price'], 'price')
            if (qty*price > cap or request.get('newClientOrderId') != 'csv2_'+candidate[:30]
                    or request.get('symbol') != symbol or request.get('timeInForce') != 'IOC'):
                raise ValueError('reserved_request_limit_or_identity_invalid')
            with self._transaction() as db:
                existing = db.execute('SELECT * FROM reservations WHERE candidate=?', (candidate,)).fetchone()
                if existing is not None:
                    if existing['plan_hash'] != signal_plan['plan_hash']:
                        raise ValueError('candidate_plan_identity_conflict')
                    return dict(status='EXISTING_RESERVATION', state=existing['state'],
                        reservation=json.loads(existing['payload']), executable=False)
                if self._reset_quarantine(db,symbol):
                    raise ValueError('symbol_quarantined_after_demo_reset')
                # Only provably never-attempted reservations expire locally.
                db.execute("UPDATE reservations SET state='EXPIRED_UNSENT' WHERE state='RESERVED' AND expires<=?", (now,))
                rows = db.execute("SELECT symbol,payload FROM reservations WHERE state IN (?,?,?,?)", ACTIVE).fetchall()
                reserved_symbols = {r['symbol'] for r in rows}
                if symbol in occupied or symbol in reserved_symbols:
                    raise ValueError('symbol_already_open_or_reserved')
                if len(occupied | reserved_symbols) >= limits['max_open_positions']:
                    raise ValueError('operator_position_limit_reached')
                holds = sum((decimal(json.loads(r['payload'])['collateral_hold_usdt'], 'active_hold') for r in rows), start=decimal(0, 'zero', positive=False))
                # Deliberately conservative when a pending hold is already
                # reflected by exchange availableBalance; never spend it twice.
                if hold+holds > available:
                    raise ValueError('available_margin_already_reserved')
                reservation = dict(allocation, status='RESERVED', reference='successor-v2:'+candidate,
                    reserved_at_ms=now, expires_at_ms=signal_plan['expires_at_ms'])
                bound = json.loads(json.dumps(binding))
                bound['risk_evidence']['reference'] = reservation['reference']
                bound['binding_hash'] = digest({k:v for k,v in bound.items() if k != 'binding_hash'})
                reservation['binding'] = bound
                # Recovery must retain the ORIGINAL plan, not a later outbox.
                reservation['signal_plan'] = signal_plan
                db.execute('INSERT INTO reservations VALUES (?,?,?,?,?,?)',
                    (candidate, signal_plan['plan_hash'], symbol, 'RESERVED', signal_plan['expires_at_ms'],
                     json.dumps(reservation, sort_keys=True, allow_nan=False)))
                return dict(status='RESERVED', reservation=reservation, executable=False,
                    occupied_after=len(occupied | reserved_symbols | {symbol}))
        except (ValueError, KeyError, TypeError, ArithmeticError, AttributeError, sqlite3.Error) as exc:
            return dict(status='REJECTED', reason=str(exc), executable=False)

    def claim_submit(self, *, candidate_id, signal_plan_hash, now_ms):
        """Durably mark attempt BEFORE transport. Repeated claim never permits send.

        Future dispatcher calls this under shared V4 write lock, after refreshing
        exchange facts. False/timeout requires exact client-ID recovery, NOT retry.
        The first caller receives an ephemeral claim token. It must either
        witness known expiry before POST or consume that token at begin_post;
        reconstructing a ledger after process death cannot recover the token.
        """
        now = clock(now_ms)
        with self._transaction() as db:
            row = db.execute('SELECT * FROM reservations WHERE candidate=?', (candidate_id,)).fetchone()
            if row is None or row['plan_hash'] != signal_plan_hash:
                raise ValueError('reservation_identity_missing_or_conflicting')
            if row['state'] != 'RESERVED':
                return dict(status=row['state'], first_attempt=False, executable=False)
            if self._reset_quarantine(db,row['symbol']):
                return dict(status='SYMBOL_QUARANTINED_AFTER_DEMO_RESET',first_attempt=False,executable=False)
            payload = json.loads(row['payload'])
            if not payload['reserved_at_ms'] <= now < row['expires']:
                self._unsent_claims.pop(candidate_id,None)
                db.execute("UPDATE reservations SET state='EXPIRED_UNSENT' WHERE candidate=?", (candidate_id,))
                return dict(status='EXPIRED_UNSENT', first_attempt=False, executable=False)
            db.execute("UPDATE reservations SET state='SUBMITTING' WHERE candidate=?", (candidate_id,))
            payload['submitted_at_ms'] = now
            db.execute('UPDATE reservations SET payload=? WHERE candidate=?',
                (json.dumps(payload, sort_keys=True, allow_nan=False), candidate_id))
            token=secrets.token_hex(16)
            self._unsent_claims[candidate_id]=token
            return dict(status='SUBMITTING', first_attempt=True, executable=False,
                binding=payload['binding'],claimed_at_ms=now,claim_token=token)

    @staticmethod
    def _reset_quarantine(db,symbol):
        # Existing reset tombstones are the owner of this safety restriction.
        # No new config universe or historical file enters the decision path.
        rows=db.execute("SELECT payload FROM reservations WHERE state='ACCOUNT_RESET_UNRESOLVED' AND symbol=? LIMIT 65",(symbol,)).fetchall()
        if len(rows)>64:raise ValueError('reset_quarantine_inventory_bound')
        for row in rows:
            if len(row['payload'])>262144:raise ValueError('reset_owner_payload_bound')
            owner=json.loads(row['payload'])
            if owner.get('symbol')!=symbol:raise ValueError('reset_owner_symbol_mismatch')
            if owner.get('account_reset',{}).get('symbol_quarantine_active') is True:
                return True
        return False

    def auto_quarantine_unresolved_resets(self):
        """Fills in a missing symbol_quarantine_active decision for any
        ACCOUNT_RESET_UNRESOLVED owner. Never overrides an explicit human
        False; only protects symbols nobody has yet decided about. This is
        the general detection this safety restriction always needed - the
        restriction itself (_reset_quarantine) was already symbol-agnostic,
        but nothing previously set the flag automatically.
        """
        quarantined = []
        with self._transaction() as db:
            rows = db.execute("SELECT candidate, payload FROM reservations WHERE state='ACCOUNT_RESET_UNRESOLVED'").fetchall()
            for row in rows:
                owner = json.loads(row['payload'])
                account_reset = owner.get('account_reset', {})
                if 'symbol_quarantine_active' in account_reset:
                    continue
                account_reset['symbol_quarantine_active'] = True
                owner['account_reset'] = account_reset
                db.execute('UPDATE reservations SET payload=? WHERE candidate=?',
                    (json.dumps(owner, sort_keys=True, allow_nan=False), row['candidate']))
                quarantined.append(owner['symbol'])
        return dict(scanned=len(rows), newly_quarantined=quarantined)

    def begin_post(self, *, candidate_id, claim_token, latest_send_ms, clock_fn):
        """Check time AFTER acquiring the last local lock, then revoke witness."""
        latest=clock(latest_send_ms)
        with self._write_lock:
            if not isinstance(claim_token,str) or self._unsent_claims.get(candidate_id)!=claim_token:
                raise ValueError('live_first_claim_witness_required')
            now=clock(clock_fn())
            if now>latest:return dict(ready=False,observed_at_ms=now)
            del self._unsent_claims[candidate_id]
            return dict(ready=True,observed_at_ms=now)

    def expire_not_sent(self, *, candidate_id, request, observed_at_ms, claimed_at_ms=None, claim_token=None):
        """Only the live pre-POST branch may release a known unsent expiry.

        Never called by recovery, a network exception, or a NOT_FOUND lookup.
        A crash remains conservative SUBMITTING/UNKNOWN; this receipt instead
        records the alive caller's decision before it invokes submit_entry.
        """
        now=clock(observed_at_ms)
        with self._transaction() as db:
            row=db.execute('SELECT * FROM reservations WHERE candidate=?',(candidate_id,)).fetchone()
            if row is None:raise ValueError('unsent_owner_missing')
            payload=json.loads(row['payload']);binding=payload['binding']
            if request!=binding['entry_request']:raise ValueError('unsent_request_identity')
            previous=payload.get('unsent_expiry_evidence')
            if row['state']=='EXPIRED_UNSENT' and previous:
                if previous['claimed_at_ms']!=claimed_at_ms or previous['request_hash']!=digest(request):
                    raise ValueError('unsent_expiry_identity_changed')
                return dict(status='EXPIRED_UNSENT',released=True,entry_write_attempted=False)
            if row['state']=='RESERVED':
                if claimed_at_ms is not None or payload.get('submitted_at_ms') is not None:
                    raise ValueError('unclaimed_unsent_state_required')
            elif row['state']=='SUBMITTING':
                if type(claimed_at_ms)is not int or payload.get('submitted_at_ms')!=claimed_at_ms or now<claimed_at_ms:
                    raise ValueError('exact_first_claim_required')
                if not isinstance(claim_token,str) or self._unsent_claims.get(candidate_id)!=claim_token:
                    raise ValueError('live_first_claim_witness_required')
            else:raise ValueError('unknown_or_sent_cannot_expire_as_unsent')
            if payload.get('entry_order') or payload.get('intent') or payload.get('recovery_failure') or payload.get('definitive_entry_rejection'):
                raise ValueError('attempted_or_recovered_cannot_expire_as_unsent')
            signal_expired=now>=payload['signal_plan']['expires_at_ms']
            quote_expired=now>original_quote_deadline(binding)
            if not signal_expired and not quote_expired:raise ValueError('unexpired_entry_cannot_be_released')
            payload['unsent_expiry_evidence']=dict(schema_version='SuccessorKnownUnsentExpiryV1',
                request_hash=digest(request),claimed_at_ms=claimed_at_ms,observed_at_ms=now,
                signal_plan_hash=row['plan_hash'],
                live_claim_witness='NOT_CLAIMED' if row['state']=='RESERVED' else 'VERIFIED_IN_CURRENT_INSTANCE',
                reason='SIGNAL_EXPIRED' if signal_expired else 'QUOTE_EXPIRED',
                entry_write_attempted=False,scope='LIVE_CALLER_BEFORE_POST_NOT_RECOVERY_INFERENCE')
            self._unsent_claims.pop(candidate_id,None)
            db.execute("UPDATE reservations SET state='EXPIRED_UNSENT',payload=? WHERE candidate=?",
                (json.dumps(payload,sort_keys=True,allow_nan=False),candidate_id))
        return dict(status='EXPIRED_UNSENT',released=True,entry_write_attempted=False)

    def record_definitive_entry_rejection(self, *, candidate_id, request, response, observed_at_ms):
        """Persist only the witnessed HTTP400/-2019 reply, never transport ambiguity."""
        error=response.get('error') if isinstance(response,dict) else None
        if (response.get('ok') is not False or response.get('http_status')!=400
                or not isinstance(error,dict) or type(error.get('code')) is not int
                or error['code']!=-2019):
            return False
        with self._transaction() as db:
            row=db.execute('SELECT * FROM reservations WHERE candidate=?',(candidate_id,)).fetchone()
            if row is None:raise ValueError('reservation_missing')
            payload=json.loads(row['payload'])
            if (row['state'] not in ('SUBMITTING','OUTCOME_UNKNOWN')
                    or request!=payload['binding']['entry_request']
                    or clock(observed_at_ms)<clock(payload['submitted_at_ms'])):
                raise ValueError('exact_attempted_rejection_required')
            payload['definitive_entry_rejection']=dict(http_status=400,error_code=-2019,
                request_hash=digest(request),observed_at_ms=observed_at_ms)
            db.execute('UPDATE reservations SET payload=? WHERE candidate=?',
                (json.dumps(payload,sort_keys=True),candidate_id))
        return True

    def reconcile_definitive_entry_rejection(self, *, candidate_id, position):
        """Caller freshly observed exact-ID NOT_FOUND plus authenticated flat symbol."""
        with self._transaction() as db:
            row=db.execute('SELECT * FROM reservations WHERE candidate=?',(candidate_id,)).fetchone()
            if row is None:raise ValueError('reservation_missing')
            payload=json.loads(row['payload']);proof=payload.get('definitive_entry_rejection') or {}
            if (row['state'] not in ('SUBMITTING','OUTCOME_UNKNOWN','TERMINAL_REJECTED')
                    or proof.get('http_status')!=400 or proof.get('error_code')!=-2019
                    or proof.get('request_hash')!=digest(payload['binding']['entry_request'])
                    or payload.get('entry_order') or payload.get('intent')
                    or position.get('symbol')!=row['symbol'] or position.get('positionSide')!='BOTH'
                    or decimal(position['positionAmt'],'amount',positive=False)!=0):
                raise ValueError('definitive_rejection_flat_identity_required')
            payload.pop('recovery_failure',None)
            self._unsent_claims.pop(candidate_id,None)
            db.execute("UPDATE reservations SET state='TERMINAL_REJECTED',payload=? WHERE candidate=?",
                (json.dumps(payload,sort_keys=True),candidate_id))
        return dict(status='TERMINAL_REJECTED',released=True,error_code=-2019)

    def reconcile_terminal_zero_fill(self, *, candidate_id, order):
        """Release attempted hold only on matching exchange terminal zero fill.

        NOT_FOUND alone cannot release a crashed/uncertain submit. Positive
        fills remain occupied for future verified protection/closure integration.
        Caller must supply authenticated exact lookup, not a cached UI row.
        """
        with self._transaction() as db:
            row = db.execute('SELECT * FROM reservations WHERE candidate=?', (candidate_id,)).fetchone()
            if row is None:
                raise ValueError('reservation_missing')
            payload = json.loads(row['payload'])
            request = payload['binding']['entry_request']
            if (order.get('symbol') != row['symbol']
                    or order.get('clientOrderId') != request['newClientOrderId']
                    or order.get('status') not in ('EXPIRED', 'CANCELED', 'REJECTED')
                    or decimal(order['executedQty'], 'executed', positive=False) != 0
                    or decimal(order['origQty'], 'original_qty') != decimal(request['quantity'], 'qty')
                    or order.get('side') != request['side'] or order.get('type') != 'LIMIT'
                    or order.get('timeInForce') != 'IOC' or order.get('positionSide') != 'BOTH'):
                raise ValueError('exact_terminal_zero_fill_required')
            if row['state'] not in ('SUBMITTING', 'OUTCOME_UNKNOWN', 'TERMINAL_ZERO_FILL'):
                raise ValueError('reservation_not_attempted')
            self._unsent_claims.pop(candidate_id,None)
            db.execute("UPDATE reservations SET state='TERMINAL_ZERO_FILL' WHERE candidate=?", (candidate_id,))
            return dict(status='TERMINAL_ZERO_FILL', released=True)

    def active(self):
        """Indexed, bounded recovery inventory; no historical log replay."""
        with self._transaction() as db:
            return [dict(json.loads(r['payload']), state=r['state']) for r in db.execute(
                'SELECT state,payload FROM reservations WHERE state IN (?,?,?,?)', ACTIVE)]

    def save_fill(self, *, candidate_id, order, position):
        from .successor_v4_intent_v2 import build_verified_fill_intent
        with self._transaction() as db:
            row = db.execute('SELECT * FROM reservations WHERE candidate=?', (candidate_id,)).fetchone()
            if row is None or row['state'] not in ('SUBMITTING','OUTCOME_UNKNOWN','FILLED'):
                raise ValueError('attempted_reservation_required')
            payload = json.loads(row['payload'])
            out = build_verified_fill_intent(signal_plan=payload['signal_plan'],
                binding=payload['binding'], order=order, position=position,
                submitted_at_ms=payload['submitted_at_ms'])
            if out['status'] != 'VERIFIED_FILL_INTENT_READY':
                raise ValueError(out['reason'])
            if payload.get('intent') and payload['intent'] != out['intent']:
                raise ValueError('verified_fill_identity_changed')
            payload.update(intent=out['intent'], entry_order=order)
            self._unsent_claims.pop(candidate_id,None)
            db.execute("UPDATE reservations SET state='FILLED',payload=? WHERE candidate=?",
                (json.dumps(payload, sort_keys=True, allow_nan=False), candidate_id))
            return payload

    def mark_unknown(self, candidate_id):
        with self._transaction() as db:
            self._unsent_claims.pop(candidate_id,None)
            db.execute("UPDATE reservations SET state='OUTCOME_UNKNOWN' WHERE candidate=? AND state='SUBMITTING'", (candidate_id,))

    def claim_emergency_exit(self, candidate_id):
        with self._transaction() as db:
            row=db.execute('SELECT payload FROM reservations WHERE candidate=?',(candidate_id,)).fetchone()
            if row is None: raise ValueError('reservation_missing')
            payload=json.loads(row['payload'])
            if payload.get('emergency_exit_attempted'): return False
            payload['emergency_exit_attempted']=True
            db.execute('UPDATE reservations SET payload=? WHERE candidate=?',
                (json.dumps(payload,sort_keys=True,allow_nan=False),candidate_id))
            return True

    def save_protection(self, *, candidate_id, orders):
        """Keep capacity occupied; exact exchange verification is caller-owned."""
        with self._transaction() as db:
            row = db.execute("SELECT payload FROM reservations WHERE candidate=? AND state='FILLED'", (candidate_id,)).fetchone()
            if row is None: raise ValueError('verified_fill_required')
            payload = json.loads(row['payload'])
            history={int(r['algoId']):r for r in payload.get('protection_history',[])+payload.get('verified_protection',[])+orders}
            if len(history)>64:raise ValueError('successor_protection_history_bound')
            payload['protection_history']=list(history.values())
            payload['verified_protection'] = orders
            payload.pop('protection_verification_failed', None)
            payload.pop('recovery_failure', None)
            db.execute('UPDATE reservations SET payload=? WHERE candidate=?',
                (json.dumps(payload, sort_keys=True, allow_nan=False), candidate_id))

    def save_emergency_result(self, *, candidate_id, result):
        from .successor_emergency_recovery_v1 import transport_receipt
        with self._transaction() as db:
            row=db.execute("SELECT payload FROM reservations WHERE candidate=? AND state='FILLED'",(candidate_id,)).fetchone()
            if row is None:raise ValueError('verified_fill_required')
            payload=json.loads(row['payload'])
            receipt=transport_receipt(payload['entry_order'],result)
            if receipt is None:return
            if not payload.get('emergency_exit_attempted'):raise ValueError('durable_emergency_claim_required')
            old=payload.get('emergency_exit_transport')
            if old and old!=receipt:raise ValueError('emergency_transport_receipt_immutable')
            payload['emergency_exit_transport']=receipt
            db.execute('UPDATE reservations SET payload=? WHERE candidate=?',
                (json.dumps(payload,sort_keys=True,allow_nan=False),candidate_id))

    def reconcile_rejected_emergency(self, *, candidate_id, evidence):
        from .successor_emergency_recovery_v1 import rejection_recovery_proof
        with self._transaction() as db:
            row=db.execute("SELECT payload FROM reservations WHERE candidate=? AND state='FILLED'",(candidate_id,)).fetchone()
            if row is None:raise ValueError('verified_fill_required')
            payload=json.loads(row['payload'])
            proof=rejection_recovery_proof(owner=payload,position=evidence['position'],lookup=evidence['lookup'],
                protection=evidence['protection'],observed_at_ms=evidence['proof']['observed_at_ms'],now_ms=int(time.time()*1000))
            orders=evidence['protection']['orders']
            history={int(o['algoId']):o for o in payload.get('protection_history',[])+payload.get('verified_protection',[])+orders}
            if len(history)>64:raise ValueError('successor_protection_history_bound')
            payload.update(emergency_exit_resolution=proof,verified_protection=orders,protection_history=list(history.values()))
            payload.pop('protection_verification_failed',None);payload.pop('recovery_failure',None)
            # Never remove emergency_exit_attempted or execution_incident.
            db.execute('UPDATE reservations SET payload=? WHERE candidate=?',
                (json.dumps(payload,sort_keys=True,allow_nan=False),candidate_id))
            return dict(status='PROTECTED_OPEN',candidate_id=candidate_id,
                        emergency_rejection_reconciled=True,new_exchange_writes=0)

    def claim_stop_move(self, **kwargs):
        from .successor_stop_moves_v2 import claim
        return claim(self, **kwargs)

    def observe_stop_move(self, **kwargs):
        from .successor_stop_moves_v2 import observe
        return observe(self, **kwargs)

    def save_owned_stop(self, *, candidate_id, entry_order_id, order):
        """Record exact verified profit-lock ownership without claiming TP health."""
        with self._transaction() as db:
            row=db.execute("SELECT payload FROM reservations WHERE candidate=? AND state='FILLED'",(candidate_id,)).fetchone()
            if row is None:raise ValueError('verified_fill_required')
            payload=json.loads(row['payload']);entry=payload['entry_order']
            quantity=decimal(order['quantity'],'stop_quantity')
            cid=str(order.get('clientAlgoId') or '')
            if (type(entry_order_id) is not int or entry_order_id!=entry['orderId']
                    or type(order.get('algoId')) is not int or order['algoId']<=0
                    or order.get('symbol')!=entry['symbol']
                    or order.get('side')!=('SELL' if entry['side']=='BUY' else 'BUY')
                    or order.get('positionSide','BOTH')!='BOTH'
                    or order.get('orderType',order.get('type'))!='STOP_MARKET'
                    or order.get('algoStatus',order.get('status'))!='NEW'
                    or order.get('reduceOnly') not in (True,'true')
                    or not cid.startswith(('v4pl_','v4ls_'))
                    or quantity>decimal(entry['executedQty'],'entry_quantity')):
                raise ValueError('successor_profit_lock_owner_invalid')
            decimal(order['triggerPrice'],'stop_trigger')
            history={int(r['algoId']):r for r in payload.get('protection_history',[])+payload.get('verified_protection',[])}
            if order['algoId'] in history and history[order['algoId']].get('clientAlgoId')!=cid:
                raise ValueError('successor_profit_lock_identity_conflict')
            history[order['algoId']]=dict(order)
            if len(history)>64:raise ValueError('successor_protection_history_bound')
            payload['protection_history']=list(history.values())
            db.execute('UPDATE reservations SET payload=? WHERE candidate=?',
                (json.dumps(payload,sort_keys=True,allow_nan=False),candidate_id))

    def record_recovery_failure(self, *, candidate_id, stage, reason):
        """Invalidate the health claim, not the protection IDs needed for audit.

        An old successful observation cannot authorize entries after a fresh
        lookup fails. Unknown writes stay occupied and are never retried.
        """
        with self._transaction() as db:
            row = db.execute('SELECT state,payload FROM reservations WHERE candidate=?', (candidate_id,)).fetchone()
            if row is None: raise ValueError('reservation_missing')
            if row['state'] not in ACTIVE: return
            payload = json.loads(row['payload'])
            payload['recovery_failure'] = dict(stage=stage, reason=reason[:160])
            # Permanent evidence, separate from recoverable health. A later
            # successful protection read must not launder an incident into
            # natural strategy performance (regardless of its final PnL).
            payload.setdefault('execution_incident', dict(stage=stage, reason=reason[:160]))
            if row['state'] == 'FILLED': payload['protection_verification_failed'] = True
            state = 'OUTCOME_UNKNOWN' if row['state'] == 'SUBMITTING' else row['state']
            db.execute('UPDATE reservations SET state=?,payload=? WHERE candidate=?',
                (state, json.dumps(payload, sort_keys=True, allow_nan=False), candidate_id))

    def save_exit_progress(self, *, candidate_id, position, exit_evidence):
        """Persist conserved partial exits without rewriting the original intent."""
        from .successor_exit_execution_v2 import exit_progress
        with self._transaction() as db:
            row=db.execute("SELECT payload FROM reservations WHERE candidate=? AND state='FILLED'",(candidate_id,)).fetchone()
            if row is None:raise ValueError('verified_fill_required')
            payload=json.loads(row['payload'])
            progress=exit_progress(entry=payload['entry_order'],position=position,exits=exit_evidence['orders'],
                owned_order_ids=exit_evidence['owned_order_ids'],submitted_at_ms=payload['submitted_at_ms'])
            payload['exit_progress']=progress
            from .successor_exit_observations_v1 import retain_exit_algo_observations
            retain_exit_algo_observations(payload, exit_evidence)
            db.execute('UPDATE reservations SET payload=? WHERE candidate=?',
                (json.dumps(payload,sort_keys=True,allow_nan=False),candidate_id))
            return payload

    def save_external_closure(self, *, candidate_id, evidence):
        """Atomically retain external incident attribution and release exact owner.

        No claim that an external order belongs to this engine. Never rewrite
        intent, natural protection history or original execution incident.
        """
        from .successor_external_close_v2 import validate_external_close
        with self._transaction() as db:
            row=db.execute('SELECT * FROM reservations WHERE candidate=?',(candidate_id,)).fetchone()
            if row is None:raise ValueError('external_close_owner_missing')
            payload=json.loads(row['payload'])
            if row['state']=='CLOSED':
                prior=payload.get('external_closure') or {}
                if prior.get('exit_order_id')!=evidence['exit_order']['orderId']:
                    raise ValueError('different_external_closure_no_rewrite')
                return dict(status='CLOSED',released=False,classification='EXTERNAL_INTERVENTION')
            owner=dict(payload,plan_hash=row['plan_hash'])
            fresh=dict(evidence,now_ms=int(time.time()*1000))
            annotation=validate_external_close(reservation=owner,state=row['state'],**fresh)
            payload.setdefault('execution_incident',dict(stage='EXTERNAL_CLOSE_RECONCILIATION',reason='external_intervention'))
            payload.update(external_closure=annotation,exit_order=evidence['exit_order'])
            # CLOSED and exclusion are one FULL-synchronous transaction.
            db.execute("UPDATE reservations SET state='CLOSED',payload=? WHERE candidate=?",
                (json.dumps(payload,sort_keys=True,allow_nan=False),candidate_id))
            return dict(status='CLOSED',released=True,classification='EXTERNAL_INTERVENTION')

    def save_closure(self, *, candidate_id, position, exit_order=None, exit_evidence=None):
        """Only exact FILLED reduce-only exit + flat symbol can release capacity.

        Natural SL/TP exits are reconciled by the existing V4 closure owner;
        no absence/timeout/NOT_FOUND is considered closure evidence here.
        """
        with self._transaction() as db:
            row = db.execute('SELECT * FROM reservations WHERE candidate=?', (candidate_id,)).fetchone()
            if row is None or row['state'] not in ('FILLED','CLOSED'):
                raise ValueError('verified_fill_required')
            payload = json.loads(row['payload']); intent = payload['intent']
            if exit_evidence is not None:
                from .successor_exit_execution_v2 import exit_progress
                progress=exit_progress(entry=payload['entry_order'],position=position,exits=exit_evidence['orders'],
                    owned_order_ids=exit_evidence['owned_order_ids'],submitted_at_ms=payload['submitted_at_ms'])
                if not progress['closure_ready'] or exit_evidence.get('cleanup_verified') is not True:
                    raise ValueError('owned_exit_cleanup_and_conserved_flat_required')
                payload.update(exit_progress=progress,exit_orders=progress['exit_orders'],
                    exit_order=max(progress['exit_orders'],key=lambda r:int(r['updateTime'])))
                from .successor_exit_observations_v1 import retain_exit_algo_observations
                retain_exit_algo_observations(payload, exit_evidence)
                db.execute("UPDATE reservations SET state='CLOSED',payload=? WHERE candidate=?",
                    (json.dumps(payload,sort_keys=True,allow_nan=False),candidate_id))
                return dict(status='CLOSED',released=True)
            if (position.get('symbol') != row['symbol'] or position.get('positionSide','BOTH') != 'BOTH'
                    or decimal(position['positionAmt'],'flat',positive=False) != 0
                    or exit_order.get('symbol') != row['symbol']
                    or exit_order.get('positionSide','BOTH') != 'BOTH'
                    or exit_order.get('status') != 'FILLED'
                    or exit_order.get('side') != ('SELL' if intent['side']=='long' else 'BUY')
                    or exit_order.get('reduceOnly') not in (True,'true')
                    or decimal(exit_order['executedQty'],'exit_qty') != decimal(intent['quantity'],'fill_qty')
                    or int(exit_order['updateTime']) < payload['submitted_at_ms']):
                raise ValueError('exact_flat_and_filled_exit_required')
            payload['exit_order'] = exit_order
            db.execute("UPDATE reservations SET state='CLOSED',payload=? WHERE candidate=?",
                (json.dumps(payload,sort_keys=True,allow_nan=False),candidate_id))
            return dict(status='CLOSED', released=True)
