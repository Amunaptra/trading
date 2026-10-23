"""Cold sidecar only. Original sealed reader, ledger and trading remain unchanged."""
import hashlib,json
from pathlib import Path
from tools.successor_prospective_accounting_20261018 import number,evaluate
from research_lab.cpc_successor_v1.signal_plan_v2 import validate_signal_plan

PACK=Path('data_lake/research/successor_zero_fill_evidence_20261018_v1')
CAPTURE=Path('data_lake/research/successor_wallet_reset_20261018_v1/goal_followup_20261018T1832_v1.json')
CID='1d11002e1296ffbc7abd52c78ea3bf420625c60b444b634793aeb012ad213af2'
JOURNAL_SHA='429284e11ff55921201ca22f6a0f0463fba6f617e70bcf2cc600a973508de2a2'
CAPTURE_SHA='03b8095f09fe781a672db24bc4e0b5f35b9114418fa99b4eee4a54d9a7d7ba6c'


def prove(item,event,observed_at_ms):
    o=item['owner'];p=o['signal_plan'];a=item['attempt'];cid=item['candidate'];b=o['binding'];q=b['entry_request']
    if (item['state']!='TERMINAL_ZERO_FILL' or a.get('status')!='TERMINAL_ZERO_FILL'
        or a.get('released') is not True or validate_signal_plan(p,now_ms=p['prepared_at_ms'])
        or any(x!=cid for x in (o['candidate_id'],p['candidate_id'],b['candidate_id'],a['candidate_id']))
        or a['plan_hash']!=p['plan_hash'] or b['signal_plan_hash']!=p['plan_hash']):
        raise ValueError('matching_terminal_owner_required')
    if (o.get('entry_order') is not None or o.get('intent') is not None or item.get('canonical') is not None):
        raise ValueError('no_contradictory_fill_or_close')
    if (event.get('schema_version')!='execution_v4_exchange_write_event_v1'
        or event.get('method')!='POST' or event.get('path')!='/fapi/v1/order'
        or event.get('ok') is not True or event.get('http_status')!=200 or event.get('error') is not None):
        raise ValueError('successful_entry_result_required')
    params=event['params'];reply=event['response_data']
    for key in ('symbol','side','type','timeInForce','newClientOrderId'):
        if params.get(key)!=q[key]:raise ValueError('exact_request_identity')
    if (q['newClientOrderId']!='csv2_'+cid[:30] or q['symbol']!=p['symbol']
        or q['side']!=('BUY' if p['side']=='long' else 'SELL')
        or q['type']!='LIMIT' or q['timeInForce']!='IOC'
        or params.get('newOrderRespType')!='RESULT'):
        raise ValueError('owned_ioc_request_required')
    if (type(reply.get('orderId')) is not int or reply['orderId']<=0
        or reply.get('symbol')!=q['symbol'] or reply.get('side')!=q['side']
        or reply.get('clientOrderId')!=q['newClientOrderId'] or reply.get('type')!='LIMIT'
        or reply.get('timeInForce')!='IOC' or reply.get('positionSide')!='BOTH'
        or reply.get('reduceOnly') is not False or reply.get('closePosition') is not False
        or reply.get('status') not in ('EXPIRED','CANCELED','REJECTED')):
        raise ValueError('owned_terminal_result_required')
    if (number(reply['executedQty'])!=0 or number(reply['cumQty'])!=0
        or number(reply['origQty'])!=number(q['quantity'])
        or number(params['quantity'])!=number(q['quantity']) or number(q['quantity'])<=0
        or number(reply['price'])!=number(q['price']) or number(params['price'])!=number(q['price'])):
        raise ValueError('exact_zero_fill_and_quantity_required')
    stamps=(o['submitted_at_ms'],reply['updateTime'],event['created_at_ms'],a['finished_at_ms'],observed_at_ms)
    if any(type(t)is not int or t<=0 for t in stamps) or list(stamps)!=sorted(stamps):
        raise ValueError('original_event_clock_required')
    return dict(candidate=cid,symbol=p['symbol'],classification='KNOWN_TERMINAL_ZERO_FILL_SIDECAR',
        entry_order_id=reply['orderId'],executed_qty=reply['executedQty'],actual_entry_confirmed=False,
        retained_in_attempt_denominator=True,trade_cash=None,trade_outcome=None,
        original_reader_or_ledger_rewritten=False,economic_cure_established=False,
        exchange_requests=0,runtime_changes=0)


def inputs():
    raw=CAPTURE.read_bytes();capture=json.loads(raw)
    if hashlib.sha256(raw).hexdigest()!=CAPTURE_SHA:raise ValueError('frozen_capture_pin')
    match=json.loads((PACK/'journal_match_v1.json').read_bytes())
    serialized=(json.dumps(match['event'],ensure_ascii=False,separators=(',',':'))+'\n').encode()
    if len(serialized)!=match['bytes'] or hashlib.sha256(serialized).hexdigest()!=JOURNAL_SHA or match['sha256']!=JOURNAL_SHA:
        raise ValueError('exact_retained_journal_line_pin')
    return capture,match,hashlib.sha256(raw).hexdigest()


def main():
    capture,match,pin=inputs();item=next(r for r in capture['owners'] if r['candidate']==CID)
    result=prove(item,match['event'],capture['observed_at_ms'])
    seal=dict(entry_window_start='2026-10-18T00:00:00+00:00',entry_window_end_exclusive='2026-10-25T00:00:00+00:00',reporting_cutoff='2026-10-26T00:00:00+00:00')
    original=evaluate(dict(capture,owners=[item],attempts=[item['attempt']],all_attempt_rows_read=True),seal)
    result.update(input_sha256=pin,journal_line_sha256=JOURNAL_SHA,journal_offset=match['offset'],
        original_reader_classification=original['records'][0]['classification'],
        original_reader_entry_membership_unknown_count=original['entry_membership_unknown_count'])
    with (PACK/'proof_v1.json').open('x') as stream:json.dump(result,stream,indent=2,sort_keys=True)
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
