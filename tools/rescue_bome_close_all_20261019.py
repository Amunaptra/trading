"""One operator-authorized Demo Close-All bracket; no quantity-based retry."""
from decimal import Decimal, ROUND_FLOOR
import json
import os
from pathlib import Path
import time
import unittest

ROOT=Path('/srv/ai-server/trading')
CLIENTS=('op_bome_closeall_sl_227296804_1','op_bome_closeall_tp_227296804_1')


def request(kind,mark,tick):
    mark=Decimal(str(mark));tick=Decimal(str(tick))
    if not mark.is_finite() or not tick.is_finite() or not mark>4*tick>0:
        raise ValueError('positive_finite_mark_tick_required')
    base=(mark/tick).to_integral_value(rounding=ROUND_FLOOR)*tick
    if kind not in ('STOP_MARKET','TAKE_PROFIT_MARKET'):raise ValueError('close_all_conditional_only')
    stop=kind=='STOP_MARKET'
    return dict(symbol='BOMEUSDT',side='SELL',positionSide='BOTH',type=kind,
        closePosition='true',workingType='MARK_PRICE',
        triggerPrice=format(base+tick*(-2 if stop else 3),'f'),clientAlgoId=CLIENTS[0 if stop else 1])


class ContractTests(unittest.TestCase):
    def test_close_only_not_quantity_retry(self):
        for kind in ('STOP_MARKET','TAKE_PROFIT_MARKET'):
            row=request(kind,'.00060646','.0000001')
            self.assertEqual(row['closePosition'],'true')
            self.assertNotIn('quantity',row);self.assertNotIn('reduceOnly',row)
            self.assertEqual(row['side'],'SELL');self.assertEqual(row['positionSide'],'BOTH')
            trigger=Decimal(row['triggerPrice'])
            self.assertTrue(trigger<Decimal('.00060646') if kind=='STOP_MARKET' else trigger>Decimal('.00060646'))
    def test_invalid(self):
        for mark,tick in [('NaN','.1'),('1','0'),('1','NaN'),('0','.1')]:
            with self.assertRaises((ValueError,ArithmeticError)):request('STOP_MARKET',mark,tick)
        with self.assertRaises(ValueError):request('MARKET','1','.1')


def main():
    assert os.readlink('/proc/self/ns/mnt')=='mnt:[4026532620]'
    from tools.successor_writer_namespace import singleton_owner
    stat=Path('/tmp/successor-v4-consumer-v2.lock').stat()
    pid=singleton_owner(Path('/proc/locks').read_text(),(os.major(stat.st_dev),os.minor(stat.st_dev),stat.st_ino))
    assert b'execution_layer_v4.successor_demo_consumer_v2' in Path(f'/proc/{pid}/cmdline').read_bytes()
    from tools.repair_successor_velvet_incident import maintenance_lock
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    from execution_layer_v4.successor_demo_consumer_v2 import atomic
    folder=ROOT/'backups/bome_close_all_rescue_20261019_v1';folder.mkdir(exist_ok=False)
    state=dict(operator_authorized=True,engineering_rescue_not_strategy=True,
        ordinary_market_without_reduce_only_forbidden=True,reads=[],actions=[])
    def save():atomic(folder/'proof.json',state)
    client=DemoTransport(json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text()))
    def get(label,path,params):
        reply=client.demo_get(path,params);state['reads'].append(dict(label=label,at_ms=int(time.time()*1000),response=reply));save()
        return reply
    def position():
        reply=get('position','/fapi/v3/positionRisk',dict(symbol='BOMEUSDT'))
        assert reply.get('ok')
        rows=[p for p in reply['data'] if p['symbol']=='BOMEUSDT' and p['positionSide']=='BOTH']
        assert len(rows)==1
        p=rows[0];qty=Decimal(p['positionAmt'])
        assert qty in (Decimal(0),Decimal(162919))
        if qty:assert Decimal(p['entryPrice'])==Decimal('.0006123')
        return p
    with maintenance_lock():
        mode=get('position_mode','/fapi/v1/positionSide/dual',{})
        assert mode.get('ok') and mode['data']['dualSidePosition'] is False
        info=client.demo_get('/fapi/v1/exchangeInfo',signed=False)
        assert info.get('ok')
        symbol=next(s for s in info['data']['symbols'] if s['symbol']=='BOMEUSDT')
        tick=next(f['tickSize'] for f in symbol['filters'] if f['filterType']=='PRICE_FILTER')
        state['symbol_rules']=symbol;save()
        for kind,identity in zip(('STOP_MARKET','TAKE_PROFIT_MARKET'),CLIENTS):
            p=position()
            if Decimal(p['positionAmt'])==0:break
            previous=get('exact_rescue_before','/fapi/v1/algoOrder',dict(clientAlgoId=identity))
            assert previous.get('ok') is False and previous.get('error',{}).get('code')==-2013
            req=request(kind,p['markPrice'],tick)
            action=dict(kind='CLOSE_ALL_CONDITIONAL',request=req,claimed_at_ms=int(time.time()*1000),response=None)
            state['actions'].append(action);save()
            action['response']=client.submit_algo_order(req);save()
            get('exact_rescue_after','/fapi/v1/algoOrder',dict(clientAlgoId=identity))
        for _ in range(12):
            p=position()
            if Decimal(p['positionAmt'])==0:break
            time.sleep(.5)
        state['final_position']=p;state['flat_verified']=Decimal(p['positionAmt'])==0;save()
        # Exact rescue children are preserved for ownership/cash verification.
        for identity in CLIENTS:
            row=get('rescue_final','/fapi/v1/algoOrder',dict(clientAlgoId=identity))
            if row.get('ok') and row['data'].get('actualOrderId'):
                get('rescue_child','/fapi/v1/order',dict(symbol='BOMEUSDT',orderId=row['data']['actualOrderId']))
        # No deletion of a bracket on an open position; no ledger-state reset.
    print(json.dumps(dict(folder=str(folder),flat_verified=state['flat_verified'],actions=state['actions'],final_position=state['final_position'])))


if __name__=='__main__':
    import sys
    if '--test' in sys.argv:unittest.main(argv=[sys.argv[0]])
    else:main()
