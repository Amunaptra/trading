"""One supplemental Demo conditional on an already protected engineering short."""
from decimal import Decimal, ROUND_DOWN


def validate_conditional(request, order):
    """Require the complete owned request before observing or cancelling it."""
    fields = ('symbol', 'side', 'positionSide', 'timeInForce', 'workingType', 'clientAlgoId')
    if (any(order.get(k) != request[k] for k in fields)
            or order.get('orderType') != request['type']
            or order.get('reduceOnly') not in (True, 'true')):
        raise ValueError('supplemental_exact_identity_required')
    try:
        equal = all(Decimal(str(order.get(k))) == Decimal(str(request[k]))
                    for k in ('price', 'triggerPrice', 'quantity'))
        valid_id = str(order.get('algoId', '')).isdigit() and int(order['algoId']) > 0
    except (ValueError, ArithmeticError, TypeError):
        equal = valid_id = False
    if not equal or not valid_id:
        raise ValueError('supplemental_exact_identity_required')


def validate_child(request, parent, child):
    """A foreign child must never reach the cancellation write path."""
    fields = ('symbol', 'side', 'positionSide', 'timeInForce')
    try:
        identity = (str(parent.get('actualOrderId', '')).isdigit()
                    and int(parent['actualOrderId']) > 0
                    and str(child.get('orderId')) == str(parent['actualOrderId']))
        geometry = (Decimal(str(child.get('price'))) == Decimal(request['price'])
                    and Decimal(str(child.get('origQty'))) == Decimal(request['quantity']))
    except (ValueError, ArithmeticError, TypeError):
        identity = geometry = False
    if (not identity or not geometry or any(child.get(k) != request[k] for k in fields)
            or child.get('type') != 'LIMIT'
            or child.get('reduceOnly') not in (True, 'true')):
        raise ValueError('supplemental_exact_child_required')


def lookup_supplemental(client, request, response, *, clock, sleep):
    """An acknowledged ID may lag visibility; bounded GET only, never re-POST."""
    if response.get('ok') is not True:
        return client.demo_get('/fapi/v1/algoOrder',{'clientAlgoId':request['clientAlgoId']})
    ack=response['data'];validate_conditional(request,ack)
    deadline=clock()+2000
    with client.read_deadline(deadline):
        while True:
            result=client.demo_get('/fapi/v1/algoOrder',{'algoId':ack['algoId']})
            if (result.get('ok') or result.get('error',{}).get('code')!=-2013
                    or clock()>=deadline):return result
            sleep(min(.2,max(0,(deadline-clock())/1000)))


def build_request(row, mark, quote, tick, now_ms):
    entry=row['entry_order'];symbol=row['symbol'];tick=Decimal(str(tick))
    if (row.get('state')!='FILLED' or entry.get('side')!='SELL'
            or not (row.get('signal_plan') or {}).get('synthetic_test')
            or len(row.get('verified_protection',[]))!=2
            or mark.get('symbol')!=symbol or type(mark.get('time')) is not int
            or not 0<=now_ms-mark['time']<=2000 or tick<=0):
        raise ValueError('protected_fresh_engineering_short_required')
    value=Decimal(str(mark['markPrice']));bid=Decimal(str(quote['best_bid']))
    if not value.is_finite() or not bid.is_finite() or min(value,bid)<=0:
        raise ValueError('positive_fresh_prices_required')
    trigger=(min(value,bid)*Decimal('.9998')/tick).to_integral_value(rounding=ROUND_DOWN)*tick-tick
    price=(value*Decimal('.98')/tick).to_integral_value(rounding=ROUND_DOWN)*tick
    if not 0<price<trigger:raise ValueError('bounded_nonfill_geometry_required')
    return dict(symbol=symbol,side='BUY',positionSide='BOTH',type='TAKE_PROFIT',
        triggerPrice=str(trigger),price=str(price),timeInForce='GTC',
        quantity=entry['executedQty'],reduceOnly='true',workingType='MARK_PRICE',
        clientAlgoId='v4tp2_qalim_'+str(entry['orderId']))


def run(consumer, plan, *, observation_seconds=40):
    from tools.successor_writer_namespace import require_manager_namespace
    require_manager_namespace()
    if observation_seconds not in (40,90):raise ValueError('bounded_observation_required')
    import requests
    from execution_layer_v4.successor_demo_gateway_v2 import milliseconds
    from execution_layer_v4.src.successor_demo_transport_v2 import DEMO
    from tools.test_successor_tp_limit_capability import probe_child,cancel_child,wait_cancelled
    row=next(r for r in consumer.ledger.active() if r['candidate_id']==plan['candidate_id'])
    with requests.Session() as session:
        session.trust_env=False
        response=session.get(DEMO+'/fapi/v1/premiumIndex',params={'symbol':plan['symbol']},timeout=(3,4))
        response.raise_for_status();mark=response.json()
    request=build_request(row,mark,consumer.gateway.market(plan['symbol']),
                          consumer.gateway.symbol_ticks[plan['symbol']],milliseconds())
    result=dict(request=request,original_stop_and_market_target_retained=True,
        supplemental_write_claimed=True,cleanup_verified=False,nonfill_verified=False)
    # Caller journals this claim BEFORE POST, even if the subsequent read fails.
    yield result
    client=consumer.gateway.client
    result['response']=client.submit_algo_order(request)
    import time
    lookup=lookup_supplemental(client,request,result['response'],clock=milliseconds,sleep=time.sleep)
    result['lookup']=lookup
    if not lookup.get('ok'):
        error=result['response'].get('error') or {}
        # Exact explicit rejection is absence, not a transient/ambiguous ACK.
        result['cleanup_verified']=(type(error.get('code')) is int and error['code'] not in (-1006,-1007)
            and lookup.get('error',{}).get('code')==-2013)
        yield result;return
    order=lookup['data']
    validate_conditional(request,order)
    observed=probe_child(client,request['symbol'],order['algoId'],timeout=observation_seconds)
    result['trigger_observation']=observed
    if observed['trigger_observed']:
        child=observed['child']['data']
        validate_conditional(request,observed['algo']['data'])
        validate_child(request,observed['algo']['data'],child)
        expected=dict(request,stopPrice=request['triggerPrice'],newClientOrderId=request['clientAlgoId'])
        checked=consumer.gateway.limit_target_order(expected,consumer.gateway.position(request['symbol']))
        result['production_child_verification']=checked
        result['nonfill_verified']=bool(checked and checked.get('successor_child_verified')
            and child.get('status')=='NEW' and Decimal(str(child['executedQty']))==0)
        result['child_cancel']=cancel_child(client,request['symbol'],child)
        result['cleanup_verified']=result['child_cancel']['verified']
    else:
        result['cancel_response']=client.cancel_algo_order(symbol=request['symbol'],algo_id=order['algoId'])
        final=wait_cancelled(client,order['algoId']);result['cancelled']=final
        result['cleanup_verified']=bool(final.get('ok') and final['data'].get('algoStatus')=='CANCELED')
    yield result
