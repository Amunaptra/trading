"""Choose ten currently compatible liquid engineering symbols; no signal authority."""
from datetime import datetime,timezone
import argparse
from decimal import Decimal,InvalidOperation
import json
from pathlib import Path
from execution_layer_v4.successor_demo_gateway_v2 import data
from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport

POOL=('ETHUSDT','XRPUSDT','BNBUSDT','DOGEUSDT','TRXUSDT','BCHUSDT','ADAUSDT','LTCUSDT',
      'SUIUSDT','NEARUSDT','AAVEUSDT','XLMUSDT','ETCUSDT','UNIUSDT','ATOMUSDT','FILUSDT',
      'OPUSDT','ARBUSDT','TONUSDT','INJUSDT','AVAXUSDT','DOTUSDT','LINKUSDT','SOLUSDT')


def select(info,quotes,membership,spread_cap,*,full_scope=False):
    if not isinstance(quotes,list):raise ValueError('batch_demo_quotes_required')
    scope=set(membership) if full_scope else set(POOL)
    rules={r['symbol']:r for r in info['symbols'] if r.get('symbol') in scope}
    books={}
    for row in quotes:
        if row.get('symbol') in books:raise ValueError('duplicate_batch_quote_symbol')
        books[row.get('symbol')]=row
    eligible=[]
    for symbol in sorted(scope):
        rule=rules.get(symbol);book=books.get(symbol)
        if not rule or not book or symbol not in membership:continue
        if rule.get('status')!='TRADING' or rule.get('contractType')!='PERPETUAL':continue
        try:
            minimum=next(Decimal(str(f['notional'])) for f in rule['filters'] if f['filterType']=='MIN_NOTIONAL')
            bid,ask=Decimal(book['bidPrice']),Decimal(book['askPrice'])
            bqty,aqty=Decimal(book['bidQty']),Decimal(book['askQty'])
            if not all(v.is_finite() for v in (minimum,bid,ask,bqty,aqty)):continue
            if minimum>=100 or bid<=0 or ask<bid or bqty*bid<100 or aqty*ask<100:continue
            spread=(ask-bid)/((ask+bid)/2)*10000
            if spread>spread_cap:continue
        except (InvalidOperation,KeyError,TypeError,StopIteration):continue
        eligible.append(dict(symbol=symbol,spread_bp=str(spread),min_notional=str(minimum)))
    # Capacity fixture selection only. Live admission still renews quotes and
    # checks original20bp cap, cost, geometry, metadata, capacity and account.
    eligible.sort(key=lambda row:(Decimal(row['spread_bp']),
        POOL.index(row['symbol']) if row['symbol'] in POOL else len(POOL),row['symbol']))
    if len(eligible)<10:raise ValueError('fewer_than_ten_currently_eligible_engineering_symbols')
    return eligible[:10]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--full-scope',action='store_true')
    options=parser.parse_args()
    root=Path('/srv/ai-server/trading')
    settings=json.loads((root/'execution_layer_v4/config/settings.json').read_text())
    policy=json.loads((root/'execution_layer_v4/config/successor_demo_activation_v2.json').read_text())
    membership=json.loads((root/policy['membership_path']).read_text())['symbols']
    client=DemoTransport(settings)
    info=data(client.demo_get('/fapi/v1/exchangeInfo',signed=False))
    quotes=data(client.demo_get('/fapi/v1/ticker/bookTicker',signed=False))
    selected=select(info,quotes,set(membership),Decimal(policy['max_demo_spread_bp']),full_scope=options.full_scope)
    proof=dict(at_utc=datetime.now(timezone.utc).isoformat(),selected=selected,
        symbols_argument=','.join(r['symbol'] for r in selected),spread_cap_bp=policy['max_demo_spread_bp'],
        exchange_writes=0,engineering_fixture_only=True,economic_validation=False,
        quotes_must_be_renewed_at_dispatch=True,public_get_calls=2,full_scope=options.full_scope)
    path=root/'research_lab/reports'/('successor_capacity_selection_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    path.write_text(json.dumps(proof,indent=2)+'\n');print(json.dumps(dict(report=str(path),**proof)))


if __name__=='__main__':main()
