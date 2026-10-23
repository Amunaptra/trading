"""Single-attempt Demo dispatcher; V4 shared lock is owned by caller.

Research plans remain NONE. Only an explicitly enabled, sealed Demo wrapper
can submit. Positive IOC fills register with existing V4 ownership before its
existing protection builder is used. Exchange ACK is never fill/protection.
"""
import json
import os
import sqlite3
from pathlib import Path

from research_lab.cpc_successor_v1.signal_plan_v2 import digest, validate_signal_plan, decimal
from .successor_demo_binding_v2 import ENVIRONMENT, original_quote_deadline


def validate_activation(policy, limits, membership_hash, entry_policy_hash):
    if (policy.get('schema_version') != 'SuccessorV4DemoActivationV2'
            or policy.get('environment') != ENVIRONMENT
            or policy.get('execution_authority') != 'V4_DEMO_SUCCESSOR_V2'
            or policy.get('orders_enabled') is not True
            or policy.get('operator_limits_sha256') != digest(limits)
            or policy.get('membership_sha256') != membership_hash
            or policy.get('entry_policy_sha256') != entry_policy_hash
            or policy.get('entry_type') != 'LIMIT_IOC'
            or policy.get('stop_target_owner') != 'ORIGINAL_SIGNAL_PLAN'):
        raise ValueError('explicit_sealed_demo_activation_required')
    if policy.get('tp_order_type','TAKE_PROFIT_MARKET') not in ('TAKE_PROFIT_MARKET','TAKE_PROFIT'):
        raise ValueError('successor_tp_order_type_invalid')


def register_intent_once(path, intent):
    """Shared-write-lock required. Bounded tail closes append/ledger crash gap.

    Each intent is small; the ten active candidates fit inside 512KiB. Canonical
    JSONL remains audit storage consumed by the established lifecycle owner.
    Partial tail is an explicit recovery error, never silently duplicated.
    """
    path = Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    raw = (json.dumps(intent,sort_keys=True,allow_nan=False,separators=(',',':'))+'\n').encode()
    if len(raw)>16384: raise ValueError('successor_intent_byte_bound')
    if path.exists():
        with path.open('rb') as stream:
            size = stream.seek(0,2); stream.seek(max(0,size-524288))
            tail = stream.read()
        if size>524288: tail = tail.split(b'\n',1)[-1]
        if tail and not tail.endswith(b'\n'): raise ValueError('canonical_intent_partial_tail')
        for line in tail.splitlines():
            if not line.strip(): continue
            row = json.loads(line)
            if row.get('client_order_id') == intent['client_order_id']:
                if row != intent: raise ValueError('canonical_intent_identity_conflict')
                return False
    with path.open('ab') as stream:
        stream.write(raw); stream.flush(); os.fsync(stream.fileno())
    return True


class DemoDispatcher:
    def __init__(self, ledger, gateway, intent_path, clock_fn, *, batch_admission=None, intent_lock=None):
        self.ledger, self.gateway = ledger, gateway
        self.intent_path, self.clock = intent_path, clock_fn
        self.batch_admission=batch_admission
        self.intent_lock=intent_lock

    def begin_entry_preflight(self,request):
        """Overlap only exact-ID GET with configure/account, never a POST.

        Result belongs to this dispatcher, not an input signal/cache. It can
        only be consumed for the identical symbol/client ID inside its original
        plan window. Legacy gateways retain the synchronous verified path.
        """
        if getattr(self,'_entry_preflight',None) is not None:
            raise ValueError('entry_preflight_already_started')
        if hasattr(self.gateway,'start_entry_lookup'):
            key=(request['symbol'],request['newClientOrderId'])
            self._entry_preflight=(key,self.gateway.start_entry_lookup(dict(request)))

    def dispatch_reserved(self, reservation):
        result=self._check_before_submit(reservation)
        if result is not None:return result
        admission=getattr(self,'batch_admission',None)
        if admission is not None:
            with admission.submit_window() as allowed:
                if not allowed:return dict(status='BATCH_ABORTED_BEFORE_CLAIM_NO_SUBMIT')
                try:result=self._claim_and_send(reservation)
                except BaseException:
                    admission.stop()
                    raise
        else:result=self._claim_and_send(reservation)
        if result is not None:return result
        return self._recover_admitted(reservation)

    def dispatch_after_prepare(self,reservation_factory,*,entry_identity=None):
        """Parallel exact-ID GET; fresh reservation/POST inside admission.

        Factory is called only if admission is open. It retains the signal
        owner's quote/cost/operator checks and transactional capacity contract.
        Caller owns the SAME process-wide V4 write lock throughout. The local
        preflight is produced by this gateway, never accepted from a signal or
        cache. It is tied only to immutable symbol/client-ID, not quote/size.
        Recovery/protection remain outside admission and are always drained.
        """
        admission=self.batch_admission
        if admission is None:raise ValueError('batch_admission_required')
        preflight=None
        self.last_preflight=None
        if entry_identity is not None:
            if admission.stopped:return dict(status='BATCH_ABORTED_BEFORE_CLAIM_NO_SUBMIT')
            symbol=entry_identity.get('symbol');client_id=entry_identity.get('newClientOrderId')
            if not isinstance(symbol,str) or not symbol or not isinstance(client_id,str) or not client_id:
                return dict(status='ENTRY_IDENTITY_INVALID_NO_SUBMIT')
            started=self.clock()
            try:
                pending=getattr(self,'_entry_preflight',None)
                if pending is None:
                    lookup=self.gateway.lookup(dict(entry_identity))
                    checked=self.clock()
                else:
                    key,future=pending
                    if key!=(symbol,client_id):
                        return dict(status='ENTRY_IDENTITY_INVALID_NO_SUBMIT')
                    evidence=future.result()
                    if (evidence.get('symbol'),evidence.get('client_id'))!=key:
                        return dict(status='ENTRY_IDENTITY_INVALID_NO_SUBMIT')
                    started=evidence['started_at_ms'];checked=evidence['finished_at_ms']
                    if type(started) is not int or type(checked) is not int or not 0<=started<=checked<=self.clock():
                        return dict(status='ENTRY_IDENTITY_INVALID_NO_SUBMIT')
                    lookup=evidence['lookup']
            except (TimeoutError,OSError,ValueError,KeyError,TypeError,ArithmeticError) as exc:
                self.last_preflight=dict(started_at_ms=started,finished_at_ms=self.clock(),
                    symbol=symbol,status='READ_UNAVAILABLE',error_type=type(exc).__name__)
                return dict(status='ENTRY_IDENTITY_READ_UNAVAILABLE_NO_SUBMIT',error_type=type(exc).__name__)
            self.last_preflight=dict(started_at_ms=started,finished_at_ms=checked,
                duration_ms=checked-started,symbol=symbol,status=lookup.get('status'))
            if lookup.get('status')!='NOT_FOUND':
                return dict(status='PREEXISTING_OR_UNKNOWN_CLIENT_ID_NO_SUBMIT')
            preflight=(symbol,client_id,checked)
        with admission.submit_window() as allowed:
            if not allowed:return dict(status='BATCH_ABORTED_BEFORE_CLAIM_NO_SUBMIT')
            try:
                prepared=reservation_factory()
                if prepared['status']!='RESERVED':return prepared
                reservation=prepared['reservation']
                result=self._check_before_submit(reservation,identity_preflight=preflight)
                if result is None:result=self._claim_and_send(reservation)
            except BaseException:
                admission.stop()
                raise
        if result is not None:return result
        return self._recover_admitted(reservation)

    def _check_before_submit(self,reservation,*,identity_preflight=None):
        plan = reservation['signal_plan']; now = self.clock()
        errors = validate_signal_plan(plan,now_ms=now)
        if errors: return dict(status='EXPIRED_OR_INVALID',reason=errors[0])
        # Symbol settings and account were reconciled while the SAME V4 lock
        # is held. Exact-ID lookup precedes the first possible write.
        request=reservation['binding']['entry_request']
        if identity_preflight is None:
            lookup = self.gateway.lookup(request)
            if lookup['status'] != 'NOT_FOUND':
                return dict(status='PREEXISTING_OR_UNKNOWN_CLIENT_ID_NO_SUBMIT')
        else:
            symbol,client_id,checked=identity_preflight
            if (request.get('symbol')!=symbol or plan['symbol']!=symbol
                    or request.get('newClientOrderId')!=client_id
                    or client_id!='csv2_'+plan['candidate_id'][:30]
                    or not plan['prepared_at_ms']<=checked<=self.clock()<plan['expires_at_ms']):
                return dict(status='PREFLIGHT_IDENTITY_OR_CLOCK_CHANGED_NO_SUBMIT')
        return self._quote_before_claim(reservation)

    def _quote_before_claim(self,reservation):
        try:deadline=original_quote_deadline(reservation['binding'])
        except (ValueError,KeyError,TypeError):
            return dict(status='QUOTE_CLOCK_UNAVAILABLE_NO_SUBMIT',entry_write_attempted=False)
        now=self.clock()
        if now>deadline:
            self.ledger.expire_not_sent(candidate_id=reservation['signal_plan']['candidate_id'],
                request=reservation['binding']['entry_request'],observed_at_ms=now)
            return dict(status='QUOTE_EXPIRED_BEFORE_CLAIM_NO_SUBMIT',released=True,entry_write_attempted=False)
        return None

    def _recover_admitted(self,reservation):
        plan=reservation['signal_plan'];admission=getattr(self,'batch_admission',None)
        result=self.recover(dict(reservation,state='SUBMITTING'))
        if admission is not None:
            for row in self.ledger.active():
                if row['candidate_id']==plan['candidate_id'] and (row['state'] in ('SUBMITTING','OUTCOME_UNKNOWN')
                        or row['state']=='FILLED' and (not row.get('verified_protection')
                            or row.get('protection_verification_failed') or row.get('emergency_exit_attempted'))):
                    admission.stop()
        return result

    def _claim_and_send(self,reservation):
        plan=reservation['signal_plan']
        admission=getattr(self,'batch_admission',None)
        if admission is not None and admission.stopped:
            return dict(status='BATCH_ABORTED_BEFORE_CLAIM_NO_SUBMIT')
        # A queued admission must not reuse a quote that became old while
        # waiting. A future consumer must refresh quote BEFORE reserving inside
        # this same admission window; this recheck is still mandatory here.
        stale=self._quote_before_claim(reservation)
        if stale is not None:return stale
        claim = self.ledger.claim_submit(candidate_id=plan['candidate_id'],
            signal_plan_hash=plan['plan_hash'],now_ms=self.clock())
        if not claim['first_attempt']: return dict(status=claim['status'])
        # Check the original price/signal lifetime AFTER the final local lock
        # wait. An alive first caller can witness known expiry before POST;
        # once that capability is consumed, crash/network ambiguity must retain
        # conservative reconciliation, never an inferred no-send release.
        post=self.ledger.begin_post(candidate_id=plan['candidate_id'],claim_token=claim['claim_token'],
            latest_send_ms=min(plan['expires_at_ms']-1,original_quote_deadline(claim['binding'])),clock_fn=self.clock)
        if not post['ready']:
            now=post['observed_at_ms']
            self.ledger.expire_not_sent(candidate_id=plan['candidate_id'],request=claim['binding']['entry_request'],
                claimed_at_ms=claim['claimed_at_ms'],claim_token=claim['claim_token'],observed_at_ms=now)
            return dict(status='DEADLINE_PASSED_AFTER_CLAIM_NO_SUBMIT' if now>=plan['expires_at_ms'] else 'QUOTE_EXPIRED_AFTER_CLAIM_NO_SUBMIT',
                released=True,entry_write_attempted=False)
        try:
            request=claim['binding']['entry_request']
            response=self.gateway.submit_entry(request)
            if isinstance(response,dict):
                self.ledger.record_definitive_entry_rejection(candidate_id=plan['candidate_id'],
                    request=request,response=response,observed_at_ms=self.clock())
        except (OSError, ValueError):
            # Lost ACK is not a second submit opportunity. Reconcile the same
            # client ID immediately, including when transport itself throws.
            self.ledger.mark_unknown(plan['candidate_id'])
            if getattr(self,'batch_admission',None) is not None:self.batch_admission.stop()
        # Exact exchange lookup remains mandatory after leaving the admission
        # window, even when submit returned RESULT. Never serialize protection.
        return None

    def recover(self, reservation):
        context = dict(stage='LOOKUP_ENTRY', order=None, position=None)
        try:
            return self._recover(reservation, context)
        except (ValueError, KeyError, TypeError, ArithmeticError, OSError, sqlite3.Error) as exc:
            candidate = reservation['candidate_id']
            reason = str(exc)[:160] if isinstance(exc, ValueError) else type(exc).__name__
            self.ledger.record_recovery_failure(candidate_id=candidate, stage=context['stage'], reason=reason)
            external_attempt=None
            if (context['stage']=='VERIFY_CONSERVED_OWNED_EXITS'
                    and reason=='successor_exit_quantity_not_conserved'
                    and context.get('position') is not None
                    and decimal(context['position']['positionAmt'],'amount',positive=False)==0
                    and hasattr(self.gateway,'external_close_evidence')):
                try:
                    matches=[r for r in self.ledger.active() if r['candidate_id']==candidate]
                    if len(matches)!=1:raise ValueError('external_recovery_owner_not_active')
                    current=matches[0]
                    witness=context.get('external_owned_witness') or {}
                    evidence=self.gateway.external_close_evidence(current,witness.get('owned_order_ids',[]))
                    return self.ledger.save_external_closure(candidate_id=candidate,evidence=evidence)
                except (ValueError,KeyError,TypeError,ArithmeticError,OSError,sqlite3.Error) as external_exc:
                    # Keep original recovery failure and occupied capacity.
                    # A failed external proof is never an owned-exit shortcut.
                    external_attempt=dict(status='UNPROVEN_NO_RELEASE',
                        error_code=str(external_exc)[:160] if isinstance(external_exc,ValueError) else type(external_exc).__name__)
            close = dict(verified=False, reason='authenticated_fill_or_position_unavailable')
            if context['order'] is not None and context['position'] is not None:
                try:
                    extra={'exit_evidence':context['exit_evidence']} if context.get('exit_evidence') is not None else {}
                    close = self.gateway.emergency_close(context['order'], context['position'],
                        claim_submit=lambda:self.ledger.claim_emergency_exit(candidate),**extra)
                    if close.get('attempted'):
                        self.ledger.save_emergency_result(candidate_id=candidate,result=close)
                    if close.get('verified') and close.get('order') and close.get('position'):
                        # Persist exact closure now when a verified intent exists.
                        rows = [r for r in self.ledger.active() if r['candidate_id'] == candidate]
                        if rows and rows[0].get('intent'):
                            if extra:
                                evidence=self.gateway.cleanup_owned_protection(rows[0]);evidence['cleanup_verified']=True
                                self.ledger.save_closure(candidate_id=candidate,position=close['position'],exit_evidence=evidence)
                            else:
                                self.ledger.save_closure(candidate_id=candidate,
                                    position=close['position'], exit_order=close['order'])
                except (ValueError, KeyError, TypeError, ArithmeticError, OSError, sqlite3.Error) as close_exc:
                    close = dict(verified=False, reason='emergency_recovery_' + type(close_exc).__name__)
            return dict(status='FILL_RECONCILIATION_OR_PROTECTION_FAILED',
                failure_stage=context['stage'], reason=reason,
                external_close_reconciliation=external_attempt,
                emergency_close_verified=bool(close.get('verified')),
                emergency_close_reason=close.get('reason'))

    def _recover(self, reservation, context):
        candidate = reservation['candidate_id']; binding = reservation['binding']
        lookup = self.gateway.lookup(binding['entry_request'])
        if lookup['status']=='NOT_FOUND':
            # Use the DURABLE reply, including after a process restart. NOT_FOUND
            # alone remains unknown; a failed write response is never a retry.
            matches=[r for r in self.ledger.active() if r['candidate_id']==candidate]
            if len(matches)==1 and matches[0].get('definitive_entry_rejection'):
                context['stage']='VERIFY_REJECTED_ENTRY_FLAT'
                return self.ledger.reconcile_definitive_entry_rejection(candidate_id=candidate,
                    position=self.gateway.position(reservation['symbol']))
        if lookup['status'] != 'FOUND':
            self.ledger.record_recovery_failure(candidate_id=candidate,
                stage='LOOKUP_ENTRY', reason='exact_entry_lookup_' + lookup['status'])
            return dict(status='OUTCOME_UNKNOWN_NO_RESUBMIT')
        order = lookup['order']
        if order.get('status') not in ('FILLED','EXPIRED','CANCELED','REJECTED'):
            # Cancel remainder and perform ONE exact relookup now. Positive
            # terminal fills must not wait for the next scheduled recovery.
            context['stage']='CANCEL_IOC_REMAINDER'
            self.gateway.cancel_entry(binding['entry_request'])
            self.ledger.mark_unknown(candidate)
            lookup = self.gateway.lookup(binding['entry_request'])
            if lookup['status'] != 'FOUND' or lookup['order'].get('status') not in ('FILLED','EXPIRED','CANCELED','REJECTED'):
                return dict(status='IOC_NONTERMINAL_CANCEL_REQUESTED')
            order = lookup['order']
        if decimal(order['executedQty'],'executed',positive=False) == 0:
            return self.ledger.reconcile_terminal_zero_fill(candidate_id=candidate,order=order)
        context.update(stage='READ_AUTHENTICATED_POSITION', order=order)
        position = self.gateway.position(reservation['symbol'])
        context['position']=position
        remaining=abs(decimal(position['positionAmt'],'amount',positive=False))
        original=decimal(order['executedQty'],'executed')
        saved=None
        if reservation.get('intent') and remaining!=original and hasattr(self.gateway,'owned_exit_evidence'):
            context['stage']='VERIFY_CONSERVED_OWNED_EXITS'
            witness=self.gateway.owned_exit_evidence(reservation)
            context['external_owned_witness']=witness
            saved=self.ledger.save_exit_progress(candidate_id=candidate,position=position,exit_evidence=witness)
            context['exit_evidence']=witness
            if remaining==0:
                context['stage']='VERIFY_OWNED_FLAT_CLEANUP'
                witness=self.gateway.cleanup_owned_protection(saved);witness['cleanup_verified']=True
                # A late child fill during cleanup must conserve quantity on
                # a NEW authenticated position read, not a stale zero snapshot.
                flat=self.gateway.position(reservation['symbol'])
                return self.ledger.save_closure(candidate_id=candidate,position=flat,exit_evidence=witness)
        if reservation.get('intent') and decimal(position['positionAmt'],'amount',positive=False)==0:
            exit_order = self.gateway.find_exit(reservation)
            if exit_order is None: return dict(status='FLAT_AWAITING_EXACT_EXIT')
            return self.ledger.save_closure(candidate_id=candidate,position=position,exit_order=exit_order)
        context['stage']='SAVE_VERIFIED_FILL'
        saved = saved or self.ledger.save_fill(candidate_id=candidate,order=order,position=position)
        if saved.get('emergency_exit_attempted'):
            # Resolve the already claimed exit; never reinstall legs while an
            # uncertain close may be executing, and never resubmit that close.
            context['stage']='RESOLVE_CLAIMED_EMERGENCY_EXIT'
            if (saved.get('emergency_exit_transport',{}).get('definitive_rejection') is True
                    and hasattr(self.gateway,'rejected_emergency_protection')):
                evidence=self.gateway.rejected_emergency_protection(saved)
                return self.ledger.reconcile_rejected_emergency(candidate_id=candidate,evidence=evidence)
            raise ValueError('emergency_exit_already_claimed')
        context['stage']='REGISTER_CANONICAL_INTENT'
        if getattr(self,'intent_lock',None) is not None:
            with self.intent_lock:register_intent_once(self.intent_path,saved['intent'])
        else:register_intent_once(self.intent_path,saved['intent'])
        context['stage']='VERIFY_EXCHANGE_PROTECTION'
        protection = self.gateway.ensure_protection(saved['intent'],position)
        if not protection['verified']:
            refreshed=self.gateway.position(reservation['symbol'])
            if (refreshed.get('positionAmt')!=position.get('positionAmt') and not context.get('position_refresh_attempted')):
                context['position_refresh_attempted']=True
                return self._recover(reservation,context)
            detail = ''
            if protection.get('missing_leg'):
                detail = ':' + protection['missing_leg'] + ':' + json.dumps(protection.get('submit_failures',[]),separators=(',',':'))
            raise ValueError('protection_not_exchange_verified' + detail)
        self.ledger.save_protection(candidate_id=candidate,orders=protection['orders'])
        return dict(status='PROTECTED_OPEN',symbol=reservation['symbol'],
            candidate_id=candidate,entry_order_id=order['orderId'],
            quantity=saved['intent']['quantity'],entry_price=saved['intent']['entry_price'],
            stop=saved['signal_plan']['stop_price'],target=saved['signal_plan']['target_price'])
