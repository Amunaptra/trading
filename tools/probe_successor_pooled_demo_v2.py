"""Read-only pooled transport timing proof. Never enables dispatch."""
import json
from pathlib import Path
import time
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway


def main():
    root=Path('/srv/ai-server/trading')
    gateway=DemoGateway(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
    batches=[]
    for _ in range(2):
        started=time.monotonic(); account=gateway.account()
        batches.append(dict(elapsed_ms=round((time.monotonic()-started)*1000),
            open_symbols=[r['symbol'] for r in account['positions'] if float(r['positionAmt'])!=0],
            entry_order_count=len(account['entry_orders']),position_mode=account['position_mode']))
    started=time.monotonic(); facts=gateway.prerequisites('BTCUSDT')
    elapsed=round((time.monotonic()-started)*1000)
    quote=gateway.market('BTCUSDT')
    proof=dict(state='POOLED_DEMO_READS_ONLY',exchange_writes=0,account_batches=batches,
        prerequisites_elapsed_ms=elapsed,commission_rate=facts['taker_rate'],
        quote_elapsed_ms=int(time.time()*1000)-quote['observed_at_ms'])
    (root/'research_lab/reports/successor_pooled_demo_v2_readonly.json').write_text(json.dumps(proof,indent=2))
    print(json.dumps(proof))


if __name__=='__main__':main()
