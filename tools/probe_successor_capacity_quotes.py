"""Two public Demo GETs to select engineering symbols; no order authority."""
from datetime import datetime,timezone
from decimal import Decimal
import json
from pathlib import Path
import time

SYMBOLS=('ETHUSDT','SOLUSDT','XRPUSDT','BNBUSDT','DOGEUSDT','LINKUSDT','TRXUSDT',
         'LTCUSDT','ADAUSDT','BCHUSDT','SUIUSDT','APTUSDT','DOTUSDT','AVAXUSDT')


def main():
    from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport
    from execution_layer_v4.successor_demo_gateway_v2 import data,protection_compatible_lot
    root=Path('/srv/ai-server/trading')
    client=DemoTransport(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
    started=int(time.time()*1000)
    with client.read_deadline(started+10000):
        rules=data(client.demo_get('/fapi/v1/exchangeInfo',signed=False))
        quotes=data(client.demo_get('/fapi/v1/ticker/bookTicker',signed=False))
    if not isinstance(quotes,list):raise ValueError('global_demo_quotes_required')
    by_symbol={row['symbol']:row for row in quotes};by_rule={row['symbol']:row for row in rules['symbols']}
    results=[]
    for symbol in SYMBOLS:
        try:
            quote=by_symbol[symbol];rule=by_rule[symbol]
            if rule.get('status')!='TRADING':raise ValueError('not_trading')
            bid,ask=Decimal(quote['bidPrice']),Decimal(quote['askPrice'])
            if not bid.is_finite() or not ask.is_finite() or not 0<bid<=ask:raise ValueError('invalid_quote')
            spread=(ask-bid)/((ask+bid)/2)*10000
            filters={r['filterType']:r for r in rule['filters']}
            lot=protection_compatible_lot(filters)
            results.append(dict(symbol=symbol,spread_bp=str(spread),
                passes_existing_20bp=spread<=20,common_min_qty=lot['minQty'],
                common_step=lot['stepSize'],bid=str(bid),ask=str(ask)))
        except (KeyError,ValueError,ArithmeticError):results.append(dict(symbol=symbol,eligible=False))
    report=root/'research_lab/reports'/('successor_capacity_quotes_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    proof=dict(started_at_ms=started,results=results,exchange_writes=0,
        requests=2,engineering_selection_only=True,production_gates_unchanged=True)
    report.write_text(json.dumps(proof,indent=2));print(json.dumps(dict(report=str(report),**proof)))


if __name__=='__main__':main()
