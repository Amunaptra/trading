"""Existing V4 protection builders over a strictly Demo-only transport."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, ROUND_HALF_UP, ROUND_CEILING, ROUND_FLOOR
from math import lcm
import time

from .src.successor_demo_transport_v2 import DemoTransport
from .src.successor_demo_binding_v2 import ENVIRONMENT
from .src.successor_v4_intent_v2 import same_exchange_entry_price
from .src.successor_exit_execution_v2 import exit_progress, target_request
from .src.successor_demo_quotes_v2 import exchange_quote_clock
from .protect_position_once import protection_plan, submit_protection_order, algo_request, round_price, fmt


def milliseconds(): return int(time.time()*1000)


def data(response):
    if response.get('ok') is not True:
        error = response.get('error')
        code = error.get('code') if isinstance(error,dict) else 'TRANSPORT_UNAVAILABLE'
        raise ValueError('demo_read_or_write_failed:'+str(code))
    return response.get('data')


class InitialConfigurationReadUnavailable(ValueError):
    """Only the initial symbolConfig GET failed, before ANY settings write."""


def protection_compatible_lot(filters):
    """One quantity must be valid for LIMIT entry AND MARKET safety exits."""
    try:
        lots=[filters[name] for name in ('LOT_SIZE','MARKET_LOT_SIZE')]
        bounds=[tuple(Decimal(str(row[key])) for key in ('minQty','maxQty','stepSize')) for row in lots]
        if any(not all(v.is_finite() for v in values) or values[0]<0
               or values[1]<=0 or values[2]<=0 or values[0]>values[1] for values in bounds):
            raise ValueError('invalid_lot_bounds')
        places=max(0,*(-values[2].as_tuple().exponent for values in bounds))
        if places>18:raise ValueError('lot_step_precision_bound')
        scale=10**places
        step=Decimal(lcm(*(int(values[2]*scale) for values in bounds)))/scale
        minimum=(max(values[0] for values in bounds)/step).to_integral_value(rounding=ROUND_CEILING)*step
        maximum=(min(values[1] for values in bounds)/step).to_integral_value(rounding=ROUND_FLOOR)*step
        if maximum<max(minimum,step):raise ValueError('no_common_lot_quantity')
        return dict(lots[0],minQty=str(minimum),maxQty=str(maximum),stepSize=str(step))
    except (KeyError,TypeError,ArithmeticError,ValueError) as exc:
        raise ValueError('entry_and_market_protection_lot_required:'+str(exc)) from None


class DemoGateway:
    def __init__(self, settings):
        self.settings = settings
        self.client = DemoTransport(settings)
        self.symbol_ticks = {}
        # Seven independent initial preparation reads share one deadline.
        self.pool = ThreadPoolExecutor(max_workers=7)

    def parallel(self, calls, *, deadline_ms=None):
        stamps = {}
        def call(k,f):
            stamps[k] = milliseconds()
            if deadline_ms is None:return f()
            with self.client.read_deadline(deadline_ms):return f()
        tasks = {k:self.pool.submit(call,k,f) for k,f in calls.items()}
        return {k:v.result() for k,v in tasks.items()}, stamps

    def _account_calls(self):
        c = self.client
        return dict(balance=c.account,positions=c.position_risk,
            entry_orders=c.open_orders,mode=lambda:c.demo_get('/fapi/v1/positionSide/dual'))

    def account(self, *, deadline_ms=None):
        values,stamps=self.parallel(self._account_calls(),deadline_ms=deadline_ms)
        return self._account_result(values,stamps)

    def _account_result(self,values,stamps):
        account, mode = data(values['balance']),data(values['mode'])
        return dict(environment=ENVIRONMENT,complete=True,
            position_mode='ONE_WAY' if mode.get('dualSidePosition') is False else 'HEDGE',
            multi_assets_margin=account.get('multiAssetsMargin'),
            read_started_at_ms={k:stamps[k] for k in ('positions','entry_orders','balance')},
            positions=data(values['positions']),entry_orders=data(values['entry_orders']),
            available_usdt=account['availableBalance'])

    def start_quotes(self, symbols):
        from .src.successor_demo_quotes_v2 import DemoQuotes
        from pathlib import Path
        from .src.demo_price_evidence_v1 import start_evidence
        import logging
        try:
            evidence=start_evidence(Path(__file__).resolve().parent.parent)
        except Exception:
            logging.getLogger(__name__).exception('Demo price evidence initialization failed; trading unchanged')
            evidence=None
        self.quotes = DemoQuotes(symbols, evidence=evidence)
        self.quotes.start()

    def market(self, symbol, *, not_before_ms=0, deadline_ms=None, max_age_ms=2000):
        if getattr(self,'quotes',None) is not None:
            try:
                return self.quotes.get(symbol,not_before_ms=not_before_ms,
                    deadline_ms=deadline_ms,max_age_ms=max_age_ms)
            except ValueError as exc:
                if (str(exc)!='demo_stream_fresh_post_plan_quote_unavailable' or deadline_ms is None
                        or deadline_ms-milliseconds()<=1000):raise
                with self.client.read_deadline(deadline_ms-1000):
                    quote=self._rest_market(symbol)
                quote['quote_transport']='DEMO_REST_FRESH_RECOVERY'
                quote['stream_recovery_reason']=str(exc)
                return self._fresh_rest_quote(quote,not_before_ms=not_before_ms,
                    deadline_ms=deadline_ms,max_age_ms=max_age_ms)
        return self._fresh_rest_quote(self._rest_market(symbol),not_before_ms=not_before_ms,
            deadline_ms=deadline_ms,max_age_ms=max_age_ms)

    def _fresh_rest_quote(self,quote,*,not_before_ms,deadline_ms,max_age_ms):
        now=milliseconds()
        if (not 0<max_age_ms<=2000 or not not_before_ms<=quote['observed_at_ms']<=now
                or now-quote['observed_at_ms']>max_age_ms
                or (deadline_ms is not None and now>=deadline_ms)):
            raise ValueError('demo_rest_recovery_quote_not_fresh')
        return quote

    def _rest_market(self,symbol):
        started = milliseconds()
        reply=self.client.demo_get('/fapi/v1/ticker/bookTicker',{'symbol':symbol},signed=False)
        payload=data(reply)
        if payload.get('symbol') != symbol: raise ValueError('demo_quote_symbol_mismatch')
        received=milliseconds()
        stamp=payload.get('time')
        try:
            observed=exchange_quote_clock(event_at_ms=stamp,transaction_at_ms=stamp,received_at_ms=received)
        except ValueError as exc:
            raise ValueError('demo_rest_recovery_quote_not_fresh:'+str(exc)) from None
        return dict(symbol=symbol,market_environment=ENVIRONMENT,ok=True,
            best_bid=payload['bidPrice'],best_ask=payload['askPrice'],
            observed_at_ms=observed,exchange_event_at_ms=stamp,exchange_transaction_at_ms=stamp,
            received_at_ms=received,read_started_at_ms=reply.get('read_started_at_ms',started),
            quote_transport='DEMO_REST')

    def _prerequisite_calls(self,symbol):
        c = self.client
        return dict(
            brackets=lambda:c.demo_get('/fapi/v1/leverageBracket',{'symbol':symbol}),
            commission=lambda:c.demo_get('/fapi/v1/commissionRate',{'symbol':symbol}),
            rules=lambda:c.demo_get('/fapi/v1/exchangeInfo',signed=False))

    def start_shared_rules(self, *, not_before_ms, deadline_ms):
        """One GET per current cohort, not a cross-close metadata cache.

        Uses the existing seven HTTP workers. The actual read starts after all
        included plans; its original deadline cannot be renewed by a sibling.
        """
        def read():
            started=milliseconds()
            if started<not_before_ms or started>=deadline_ms:
                raise ValueError('shared_rules_outside_original_window')
            with self.client.read_deadline(deadline_ms):
                reply=self.client.demo_get('/fapi/v1/exchangeInfo',signed=False)
            return reply,started
        return self.pool.submit(read)

    def prerequisites(self, symbol, *, deadline_ms=None, shared_rules=None):
        if shared_rules is not None and type(deadline_ms) is not int:
            raise ValueError('shared_rules_original_deadline_required')
        calls=self._prerequisite_calls(symbol)
        if shared_rules is not None:del calls['rules']
        values,stamps=self.parallel(calls,deadline_ms=deadline_ms)
        if shared_rules is not None:
            remaining=max(.001,(deadline_ms-milliseconds())/1000)
            values['rules'],stamps['rules']=shared_rules.result(timeout=remaining)
        return self._prerequisite_result(symbol,values,stamps)

    def preparation(self,symbol, *, deadline_ms):
        values,stamps=self.parallel(dict(self._prerequisite_calls(symbol),**self._account_calls()),deadline_ms=deadline_ms)
        return self._prerequisite_result(symbol,values,stamps),self._account_result(values,stamps)

    def _prerequisite_result(self,symbol,values,stamps):
        brackets = data(values['brackets'])
        if isinstance(brackets,list): brackets=next((r for r in brackets if r['symbol']==symbol),None)
        if not isinstance(brackets,dict) or brackets.get('symbol')!=symbol or Decimal(str(brackets.get('notionalCoef',1))) != 1:
            raise ValueError('bracket_symbol_or_nonstandard_multiplier')
        info=next((r for r in data(values['rules'])['symbols'] if r['symbol']==symbol),None)
        if info is None:raise ValueError('demo_symbol_rules_missing')
        if info.get('status')!='TRADING' or info.get('contractType')!='PERPETUAL':
            raise ValueError('demo_symbol_not_tradeable')
        filters={r['filterType']:r for r in info['filters']}
        self.symbol_ticks[symbol]=filters['PRICE_FILTER']['tickSize']
        lot=protection_compatible_lot(filters)
        rules=dict(symbol=symbol,market_environment=ENVIRONMENT,
            tick_size=filters['PRICE_FILTER']['tickSize'],step_size=lot['stepSize'],
            min_qty=lot['minQty'],max_qty=lot['maxQty'],
            min_notional=filters['MIN_NOTIONAL']['notional'])
        fee=data(values['commission'])
        if fee.get('symbol')!=symbol: raise ValueError('commission_symbol_mismatch')
        taker=Decimal(fee['takerCommissionRate'])
        if not Decimal(0)<=taker<Decimal('.01'): raise ValueError('commission_rate_invalid')
        return dict(rules=rules,taker_rate=str(taker),commission_at_ms=stamps['commission'],
            brackets=dict(environment=ENVIRONMENT,symbol=symbol,observed_at_ms=stamps['brackets'],
                brackets=brackets['brackets']))

    def configure(self, symbol, leverage, *, deadline_ms=None):
        # Same shared V4 write lock is held; caller verified symbol flat.
        if type(leverage) is not int or not 5<=leverage<=20: raise ValueError('operator_leverage_range')
        def current(*, initial=False):
            # Always authenticated and newly read in this call. No cross-signal
            # cache, no settings ACK used as proof of the resulting account state.
            reply=self.client.demo_get('/fapi/v1/symbolConfig',{'symbol':symbol})
            if initial and reply.get('ok') is not True:
                try:data(reply)
                except ValueError as exc:raise InitialConfigurationReadUnavailable(str(exc)) from None
            rows=data(reply)
            if not isinstance(rows,list) or not all(isinstance(r,dict) for r in rows):
                raise ValueError('exact_demo_symbol_config_required')
            matches=[r for r in rows if r.get('symbol')==symbol]
            if len(matches)!=1:raise ValueError('exact_demo_symbol_config_required')
            row=matches[0];value=row.get('leverage')
            if (row.get('marginType') not in ('ISOLATED','CROSSED')
                    or isinstance(value,bool) or not isinstance(value,(int,str))
                    or not str(value).isascii() or not str(value).isdigit()
                    or not (0 if initial else 1)<=int(value)<=125):
                raise ValueError('demo_symbol_config_invalid')
            return dict(margin_type=row['marginType'],leverage=int(value))
        # Demo returns leverage=0 for an unconfigured symbol. This is not
        # verified leverage: force the explicit settings POST and require a
        # positive, exact authenticated readback before admitting an entry.
        if deadline_ms is None:
            before=current(initial=True)
        else:
            # Retry applies ONLY to this GET within the unchanged signal window.
            # Leave the scope before any settings POST; writes remain single-shot.
            with self.client.read_deadline(deadline_ms):before=current(initial=True)
        changes={}
        if before['margin_type']!='ISOLATED':
            changes['margin']=lambda:self.client.set_margin_type(symbol,'ISOLATED')
        if before['leverage']!=leverage:
            changes['leverage']=lambda:self.client.set_leverage(symbol,leverage)
        if not changes:
            return dict(status='VERIFIED_ALREADY_CONFIGURED',symbol=symbol,leverage=leverage,
                margin_type='ISOLATED',configuration_writes=0,authenticated_config_reads=1)
        values,_=self.parallel(changes)
        for response in values.values():data(response)
        after=current()
        if after['margin_type']!='ISOLATED' or after['leverage']!=leverage:
            raise ValueError('demo_margin_leverage_not_verified')
        return dict(status='CHANGED_AND_VERIFIED',symbol=symbol,leverage=leverage,
            margin_type='ISOLATED',configuration_writes=len(changes),authenticated_config_reads=2)

    def lookup(self, request):
        response=self.client.demo_get('/fapi/v1/order',{'symbol':request['symbol'],
            'origClientOrderId':request['newClientOrderId']})
        if response.get('ok'): return dict(status='FOUND',order=response['data'])
        if isinstance(response.get('error'),dict) and response['error'].get('code')==-2013:
            return dict(status='NOT_FOUND')
        return dict(status='UNKNOWN')

    def start_entry_lookup(self, request):
        """One immutable-ID GET on the existing bounded HTTP pool; no writes."""
        request=dict(request)
        def read():
            began=milliseconds();result=self.lookup(request)
            return dict(symbol=request['symbol'],client_id=request['newClientOrderId'],
                started_at_ms=began,finished_at_ms=milliseconds(),lookup=result)
        return self.pool.submit(read)

    def submit_entry(self, request):
        return self.client.submit_order(dict(request,newOrderRespType='RESULT'))

    def cancel_entry(self, request):
        return self.client.signed_delete('/fapi/v1/order',{'symbol':request['symbol'],
            'origClientOrderId':request['newClientOrderId']})

    def position(self, symbol):
        rows=data(self.client.position_risk(symbol))
        matches=[r for r in rows if r['symbol']==symbol and r.get('positionSide')=='BOTH']
        if not matches:
            # V3 omits inactive/flat rows. Verify zero from authenticated V2;
            # never synthesize a zero amount from missing data or a timeout.
            rows=data(self.client.demo_get('/fapi/v2/positionRisk',{'symbol':symbol}))
            matches=[r for r in rows if r['symbol']==symbol and r.get('positionSide')=='BOTH']
        if len(matches)!=1: raise ValueError('exact_demo_position_missing')
        return matches[0]

    def ensure_protection(self, intent, position, *, allow_submit=True):
        # Generic V4 builder owns IDs, working type, Algo API transport. No
        # new parallel protection strategy, max-loss-cap, trailing or new TP.
        plan=protection_plan(intent,self.settings)
        ticks=getattr(self,'symbol_ticks',{})
        symbol=intent['symbol']
        if symbol not in ticks:
            # Fresh entry already warmed these Demo rules in prerequisites.
            # Recovery after process restart loads once, not every cycle.
            info=data(self.client.demo_get('/fapi/v1/exchangeInfo',signed=False))
            rules=next(r for r in info['symbols'] if r['symbol']==symbol)
            ticks[symbol]=next(r['tickSize'] for r in rules['filters'] if r['filterType']=='PRICE_FILTER')
            self.symbol_ticks=ticks
        tick=Decimal(ticks[symbol])
        if tick<=0:raise ValueError('demo_protection_tick_invalid')
        for key in ('stop_loss','take_profit_1'):
            raw=Decimal(str(plan[key]['stopPrice']))
            nearest=(raw/tick).to_integral_value(rounding=ROUND_HALF_UP)*tick
            # First remove floating representation noise at a grid point.
            # Otherwise risk cannot increase: stop tighter, target nearer.
            if abs(raw-nearest)<=abs(raw)*Decimal('1e-12'):
                emitted=nearest
            else:
                upward=(intent['side']=='long')==(key=='stop_loss')
                emitted=round_price(raw,tick,'up' if upward else 'down')
            plan[key]['stopPrice']=fmt(emitted)
        qty=intent['quantity']; desired=[]
        for key in ('stop_loss','take_profit_1'):
            request=dict(plan[key],quantity=qty,workingType=self.settings.get('working_type','MARK_PRICE'))
            if key=='take_profit_1':
                request=target_request(request,order_type=plan[key]['type'])
            desired.append(request)
        current=data(self.client.open_algo_orders(intent['symbol']))
        if isinstance(current,dict): current=current.get('orders',[])
        existing={r.get('clientAlgoId'):r for r in current}
        def tighter_stop(row):
            trigger=Decimal(str(row.get('triggerPrice',0)))
            original=Decimal(str(plan['stop_loss']['stopPrice']))
            return (str(row.get('clientAlgoId','')).startswith(('v4stop_','v4pl_','v4stopfix_'))
                and row.get('orderType',row.get('type'))=='STOP_MARKET'
                and row.get('side')==plan['stop_loss']['side'] and row.get('positionSide','BOTH')=='BOTH'
                and row.get('reduceOnly') in (True,'true') and row.get('algoStatus',row.get('status'))=='NEW'
                and row.get('workingType')==self.settings.get('working_type','MARK_PRICE')
                and Decimal(str(row.get('quantity',0)))>=abs(Decimal(position['positionAmt']))
                and (trigger>=original if intent['side']=='long' else Decimal(0)<trigger<=original))
        failures=[]; exact_prior={}
        for request in desired:
            if request['type']=='STOP_MARKET' and any(tighter_stop(row) for row in current): continue
            if request['newClientOrderId'] not in existing:
                if request['type']=='TAKE_PROFIT':
                    prior=self.limit_target_order(request,position)
                    # An activated LIMIT child has left openAlgoOrders but
                    # remains a real TP. A known completed/canceled Algo must
                    # NEVER be submitted again under its original identity.
                    if prior is not None:continue
                else:
                    # Triggered MARKET parents disappear from open lists.
                    # Exact original identity, not list absence, decides whether
                    # this is a first placement. Never recreate a known parent.
                    expected=algo_request(request)
                    reply=self.client.demo_get('/fapi/v1/algoOrder',{'clientAlgoId':expected['clientAlgoId']})
                    if reply.get('ok') is True:
                        prior=reply['data']
                        if (prior.get('clientAlgoId')!=expected['clientAlgoId']
                                or prior.get('symbol')!=intent['symbol']):
                            raise ValueError('original_protection_identity_changed')
                        exact_prior[expected['clientAlgoId']]=prior
                        continue
                    if not (isinstance(reply.get('error'),dict) and reply['error'].get('code')==-2013):
                        raise ValueError('original_protection_exact_lookup_unavailable')
                if not allow_submit:continue
                reply=submit_protection_order(self.client,request)
                if not reply.get('ok'):
                    error=reply.get('response',{}).get('error',{})
                    code=error.get('code') if isinstance(error,dict) else None
                    failures.append(dict(leg=request['type'],code=code if isinstance(code,int) else 'TRANSPORT_OR_UNKNOWN'))
        current=data(self.client.open_algo_orders(intent['symbol']))
        if isinstance(current,dict): current=current.get('orders',[])
        existing={r.get('clientAlgoId'):r for r in current}
        verified=[]
        for request in desired:
            if request['type']=='STOP_MARKET':
                stop=next((row for row in current if tighter_stop(row)),None)
                if stop:
                    verified.append(stop); continue
            expected=algo_request(request); row=existing.get(expected['clientAlgoId']) or exact_prior.get(expected['clientAlgoId'])
            if request['type']=='TAKE_PROFIT' and row is None:
                row=self.limit_target_order(request,position)
            if (not row or row.get('symbol')!=intent['symbol']
                    or row.get('clientAlgoId')!=expected['clientAlgoId'] or row.get('successor_child_invalid')
                    or row.get('side')!=expected['side'] or row.get('positionSide','BOTH')!='BOTH'
                    or row.get('orderType',row.get('type'))!=expected['type']
                    or Decimal(str(row.get('triggerPrice',0)))!=Decimal(str(expected['triggerPrice']))
                    or Decimal(str(row.get('quantity',0)))!=Decimal(qty)
                    or row.get('reduceOnly') not in (True,'true')
                    or row.get('workingType')!=expected['workingType']
                    or (row.get('algoStatus',row.get('status'))!='NEW' and not row.get('successor_child_verified'))
                    or request['type']=='TAKE_PROFIT' and (Decimal(str(row.get('price',0)))!=Decimal(expected['price'])
                        or row.get('timeInForce')!='GTC')):
                return dict(verified=False,orders=verified,submit_failures=failures,
                    missing_leg=request['type'],original_algo_state=row.get('algoStatus') if row else None)
            verified.append(row)
        return dict(verified=True,orders=verified)

    def rejected_emergency_protection(self, reservation):
        """Read-only proof. No reset, new close or protection POST on this path."""
        observed=milliseconds();entry=reservation['entry_order']
        lookup=self.lookup(dict(symbol=entry['symbol'],newClientOrderId='sv2exit_'+str(entry['orderId'])))
        position=self.position(entry['symbol'])
        normal=data(self.client.open_orders(entry['symbol']))
        if normal:raise ValueError('pending_regular_orders_prevent_recovery')
        protection=self.ensure_protection(reservation['intent'],position,allow_submit=False)
        current_ids={o['algoId'] for o in protection.get('orders',[])}
        historical={int(o['algoId']):o for o in reservation.get('protection_history',[])+reservation.get('verified_protection',[])}
        if len(historical)>64:raise ValueError('successor_protection_history_bound')
        protection['historical_parent_observations']=[data(self.client.demo_get('/fapi/v1/algoOrder',{'algoId':identity}))
            for identity in historical if identity not in current_ids]
        from .src.successor_emergency_recovery_v1 import rejection_recovery_proof
        proof=rejection_recovery_proof(owner=reservation,position=position,lookup=lookup,
            protection=protection,observed_at_ms=observed,now_ms=milliseconds())
        return dict(proof=proof,position=position,lookup=lookup,protection=protection)

    def limit_target_order(self, request, position):
        """Exact Algo->child proof, not a missing-TP/re-submit assumption."""
        expected=algo_request(request)
        response=self.client.demo_get('/fapi/v1/algoOrder',{'clientAlgoId':expected['clientAlgoId']})
        if not response.get('ok'):
            if isinstance(response.get('error'),dict) and response['error'].get('code')==-2013:return None
            raise ValueError('limit_tp_exact_lookup_unavailable')
        row=dict(response['data'])
        # Leave bad/terminal identities visible to common verification; their
        # existence prevents any duplicate protection POST.
        actual=row.get('actualOrderId')
        if actual and int(actual)>0:
            child=data(self.client.demo_get('/fapi/v1/order',{'symbol':request['symbol'],'orderId':int(actual)}))
            amount=Decimal(child['executedQty']);original=Decimal(child['origQty'])
            if (child.get('orderId')!=int(actual) or child.get('symbol')!=request['symbol']
                    or child.get('side')!=request['side'] or child.get('positionSide')!='BOTH'
                    or child.get('type')!='LIMIT' or child.get('timeInForce')!='GTC'
                    or child.get('reduceOnly') not in (True,'true')
                    or Decimal(child['price'])!=Decimal(expected['price'])
                    or original!=Decimal(request['quantity']) or not 0<=amount<original
                    or original-amount<abs(Decimal(position['positionAmt']))
                    or child.get('status') not in ('NEW','PARTIALLY_FILLED')):
                return dict(row,successor_child_invalid=True)
            if amount:
                average=Decimal(child['avgPrice']);bound=Decimal(child['price'])
                if not (average<=bound if child['side']=='BUY' else average>=bound):
                    raise ValueError('limit_tp_child_fill_outside_price_bound')
            row.update(successor_child_verified=True,successor_child_order=child)
        return row

    def owned_exit_evidence(self, reservation):
        """Read ONLY durable owned Algo IDs and the deterministic owned exit."""
        symbol=reservation['symbol'];entry=reservation['entry_order'];orders={};legs={};observations=[]
        for leg in reservation.get('protection_history',[])+reservation.get('verified_protection',[]):
            legs[int(leg['algoId'])]=leg
        from execution_layer_v4.src.successor_stop_moves_v2 import pending_leg
        pending=pending_leg(self.client,reservation)
        if pending is not None:legs[pending['algoId']]=pending
        if len(legs)>64:raise ValueError('successor_protection_history_bound')
        readings,_=self.parallel({str(identity):lambda identity=identity:
            self.client.demo_get('/fapi/v1/algoOrder',{'algoId':identity}) for identity in legs},
            deadline_ms=milliseconds()+8000)
        for identity,leg in legs.items():
            row=data(readings[str(identity)])
            if (int(row['algoId'])!=identity or row.get('clientAlgoId')!=leg.get('clientAlgoId')
                    or row.get('symbol')!=symbol):raise ValueError('owned_exit_algo_identity_changed')
            observations.append(dict(received_at_ms=milliseconds(),response=dict(row)))
            actual=row.get('actualOrderId')
            if actual and int(actual)>0:
                child=data(self.client.demo_get('/fapi/v1/order',{'symbol':symbol,'orderId':int(actual)}))
                if child.get('orderId')!=int(actual):raise ValueError('owned_exit_child_identity_changed')
                orders[int(actual)]=child
        client_id='sv2exit_'+str(entry['orderId'])
        lookup=self.lookup(dict(symbol=symbol,newClientOrderId=client_id))
        if lookup['status']=='UNKNOWN':raise ValueError('owned_emergency_exit_lookup_unknown')
        if lookup['status']=='FOUND':
            row=lookup['order']
            if row.get('clientOrderId')!=client_id:raise ValueError('owned_emergency_exit_identity_changed')
            orders[int(row['orderId'])]=row
        return dict(orders=list(orders.values()),owned_order_ids=list(orders),owned_algo_ids=list(legs),
            algo_observations=observations)

    def external_close_evidence(self,reservation,owned_exit_ids):
        """GET-only external full-close evidence, distinct from owned SL/TP.

        No cancellation, settings write or emergency close. Empty/ambiguous
        responses cannot release an owner. Caller persists exclusion atomically.
        """
        from .src.successor_external_close_v2 import validate_external_close
        symbol=reservation['symbol'];saved=reservation['entry_order']
        initial=self.position(symbol)
        if Decimal(initial['positionAmt'])!=0:raise ValueError('external_close_requires_flat')
        at=milliseconds();start=int(saved['time'])
        if not 0<=at-start<=24*3600*1000:raise ValueError('external_close_history_window_bound')
        trades=data(self.client.demo_get('/fapi/v1/userTrades',dict(symbol=symbol,startTime=start,endTime=at,limit=1000)))
        if not isinstance(trades,list) or len(trades)>=1000:raise ValueError('external_close_trade_bound')
        exits={t['orderId'] for t in trades if int(t['time'])>=start and t['orderId']!=saved['orderId']}
        if len(exits)!=1:raise ValueError('external_close_exclusive_exit_required')
        exit_id=next(iter(exits))
        if exit_id in owned_exit_ids:raise ValueError('external_close_cannot_adopt_owned_exit')
        rows,_=self.parallel({
            'entry':lambda:self.client.demo_get('/fapi/v1/order',dict(symbol=symbol,orderId=saved['orderId'])),
            'exit':lambda:self.client.demo_get('/fapi/v1/order',dict(symbol=symbol,orderId=exit_id)),
            'normal':lambda:self.client.open_orders(symbol),
            'algos':lambda:self.client.open_algo_orders(symbol)},deadline_ms=at+8000)
        values={k:data(v) for k,v in rows.items()}
        algos=values['algos'];algos=algos['orders'] if isinstance(algos,dict) else algos
        # Final authenticated flatness after the trade/order reads, not the
        # earlier position observation that initiated recovery.
        final=self.position(symbol)
        evidence=dict(entry=values['entry'],exit_order=values['exit'],position=final,trades=trades,
            normal_orders=values['normal'],algo_orders=algos,owned_exit_ids=list(owned_exit_ids),
            observed_at_ms=at,now_ms=milliseconds(),window_start_ms=start,window_end_ms=at)
        owner=dict(reservation,plan_hash=reservation['signal_plan']['plan_hash'])
        validate_external_close(reservation=owner,state=reservation['state'],**evidence)
        return evidence

    def cleanup_owned_protection(self,reservation):
        """Flatness first; cancel exact owned parents/children, never all orders."""
        symbol=reservation['symbol'];live=self.position(symbol)
        if Decimal(live['positionAmt'])!=0:raise ValueError('owned_cleanup_requires_authenticated_flat')
        legs={int(r['algoId']):r for r in reservation.get('protection_history',[])+reservation.get('verified_protection',[])}
        from execution_layer_v4.src.successor_stop_moves_v2 import pending_leg
        pending=pending_leg(self.client,reservation)
        if pending is not None:legs[pending['algoId']]=pending
        if len(legs)>64:raise ValueError('successor_protection_history_bound')
        for identity,expected in legs.items():
            row=data(self.client.demo_get('/fapi/v1/algoOrder',{'algoId':identity}))
            if row.get('clientAlgoId')!=expected.get('clientAlgoId') or row.get('symbol')!=symbol:
                raise ValueError('owned_cleanup_algo_identity_changed')
            if row['algoStatus']=='NEW':
                self.client.cancel_algo_order(symbol=symbol,algo_id=identity)
                deadline=time.monotonic()+5
                while True:
                    row=data(self.client.demo_get('/fapi/v1/algoOrder',{'algoId':identity}))
                    if row['algoStatus'] in ('CANCELED','FINISHED','EXPIRED','REJECTED'):break
                    if time.monotonic()>=deadline:raise ValueError('owned_algo_cancel_unverified')
                    time.sleep(.25)
            if row['algoStatus'] not in ('CANCELED','FINISHED','EXPIRED','REJECTED'):
                raise ValueError('owned_algo_terminal_state_unverified')
            actual=row.get('actualOrderId')
            if actual and int(actual)>0:
                child=data(self.client.demo_get('/fapi/v1/order',{'symbol':symbol,'orderId':int(actual)}))
                if child.get('orderId')!=int(actual):raise ValueError('owned_cleanup_child_identity_changed')
                if child['status'] in ('NEW','PARTIALLY_FILLED'):
                    self.client.signed_delete('/fapi/v1/order',{'symbol':symbol,'orderId':int(actual)})
                    deadline=time.monotonic()+5
                    while True:
                        child=data(self.client.demo_get('/fapi/v1/order',{'symbol':symbol,'orderId':int(actual)}))
                        if child['status'] in ('CANCELED','FILLED','EXPIRED','EXPIRED_IN_MATCH'):break
                        if time.monotonic()>=deadline:raise ValueError('owned_child_cancel_unverified')
                        time.sleep(.25)
                if child['status'] not in ('CANCELED','FILLED','EXPIRED','EXPIRED_IN_MATCH'):
                    raise ValueError('owned_child_terminal_state_unverified')
        return self.owned_exit_evidence(reservation)

    def emergency_close(self, entry_order, position, *, allow_submit=False, claim_submit=None, exit_evidence=None):
        # Verify ownership on a NEW authenticated read, not an earlier ACK/UI.
        live=self.position(entry_order['symbol'])
        qty=Decimal(entry_order['executedQty']); sign=1 if entry_order['side']=='BUY' else -1
        if exit_evidence is not None:
            progress=exit_progress(entry=entry_order,position=live,exits=exit_evidence['orders'],
                owned_order_ids=exit_evidence['owned_order_ids'],submitted_at_ms=int(entry_order['time']))
            qty=Decimal(progress['remaining_quantity'])
        if (qty<=0 or Decimal(live['positionAmt'])!=sign*qty
                or not same_exchange_entry_price(live['entryPrice'],entry_order['avgPrice'],entry_order=entry_order)
                or live.get('positionSide')!='BOTH'):
            return dict(verified=False,reason='emergency_close_ownership_mismatch')
        client_id='sv2exit_'+str(entry_order['orderId'])
        transport={}
        existing=self.lookup(dict(symbol=entry_order['symbol'],newClientOrderId=client_id))
        # Claim only after ownership and exact NOT_FOUND, immediately before
        # transport. Failed ownership must not consume the single exit attempt.
        if existing['status']=='NOT_FOUND' and (claim_submit() if claim_submit else allow_submit):
            # No retry if this outcome is unknown. ReduceOnly also cannot
            # reverse a position if the existing stop wins the race.
            request=dict(symbol=entry_order['symbol'],side='SELL' if sign==1 else 'BUY',
                type='MARKET',positionSide='BOTH',reduceOnly='true',quantity=str(qty),
                newClientOrderId=client_id,newOrderRespType='RESULT')
            transport=dict(attempted=True,request=request,attempted_at_ms=milliseconds())
            try:transport['submit_response']=self.client.submit_order(request)
            except (OSError,ValueError) as exc:
                transport['submit_response']=dict(ok=False,http_status=None,error=dict(code=type(exc).__name__))
            try:existing=self.lookup(dict(symbol=entry_order['symbol'],newClientOrderId=client_id))
            except (OSError,ValueError):existing=dict(status='UNKNOWN')
        if existing['status']!='FOUND': return dict(verified=False,lookup_status=existing['status'],**transport)
        exit_order=existing['order']; flat=self.position(entry_order['symbol'])
        return dict(verified=exit_order.get('status')=='FILLED' and Decimal(flat['positionAmt'])==0,
            order=exit_order,position=flat,**transport)

    def find_exit(self, reservation):
        # Deterministic emergency close or underlying triggered SL/TP order.
        symbol=reservation['symbol']; entry=reservation['entry_order']
        lookup=self.lookup(dict(symbol=symbol,newClientOrderId='sv2exit_'+str(entry['orderId'])))
        if lookup['status']=='FOUND': return lookup['order']
        for leg in reservation.get('verified_protection',[]):
            row=data(self.client.demo_get('/fapi/v1/algoOrder',{'algoId':leg['algoId']}))
            actual=row.get('actualOrderId')
            if actual and int(actual)>0:
                return data(self.client.demo_get('/fapi/v1/order',{'symbol':symbol,'orderId':actual}))
        return None
