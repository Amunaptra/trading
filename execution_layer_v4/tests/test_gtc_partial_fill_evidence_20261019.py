import json
from pathlib import Path
from decimal import Decimal as D

P=Path('data_lake/research/successor_risk_exit_math_20261019_v1/heartbeat_20261019T0215_v1.json')

def test_expired_ioc_nonzero_fill_is_preserved_as_real_trade():
    c=json.loads(P.read_bytes())
    row=next(r for r in c['owners'] if r['state']=='CLOSED')
    o=row['owner'];entry=o['entry_order']
    assert row['canonical']['symbol']=='GTCUSDT'
    assert entry['status']=='EXPIRED' and D(entry['origQty'])==D('372.1')
    assert D(entry['executedQty'])==D('19')
    assert D(entry['cumQuote'])==D('5.0806')
    assert sum(D(x['executedQty']) for x in o['exit_orders'])==D('19')
    assert row['canonical']['net_pnl_usdt']=='0.10229297'

def test_protection_covers_actual_fill_not_expired_remainder():
    c=json.loads(P.read_bytes())
    o=next(r for r in c['owners'] if r['state']=='CLOSED')['owner']
    legs=o['protection_history']+o.get('verified_protection',[])
    assert legs
    assert all(D(x['quantity'])==D('19') for x in legs)
    actual_risk=D('19')*(D(o['entry_order']['avgPrice'])-D(o['original_stop_price']))
    assert actual_risk==D('.13965')
