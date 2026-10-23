"""Demo read-only preparation timings; no configuration/order writes."""
import json
from pathlib import Path
import time
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway

root=Path('/srv/ai-server/trading')
gateway=DemoGateway(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
if hasattr(gateway,'start_quotes'):
    gateway.start_quotes(['BTCUSDT','NEARUSDT'])
else:
    import importlib.util
    spec=importlib.util.spec_from_file_location('execution_layer_v4.src.successor_demo_quotes_v2','/tmp/successor_demo_quotes_v2.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    gateway.quotes=module.DemoQuotes(['BTCUSDT','NEARUSDT']);gateway.quotes.start()
out=[]
for name, call in [('prerequisites',lambda:gateway.prerequisites('NEARUSDT')),
                   ('account',gateway.account),('quote',lambda:gateway.quotes.get('NEARUSDT')),
                   ('warm_prerequisites',lambda:gateway.prerequisites('NEARUSDT')),
                   ('warm_account',gateway.account),('warm_quote',lambda:gateway.quotes.get('NEARUSDT'))]:
    start=time.monotonic()
    try:
        result=call()
        detail=dict(quote_age_ms=int(time.time()*1000)-result['observed_at_ms']) if 'quote' in name else {}
        out.append(dict(stage=name,duration_ms=round((time.monotonic()-start)*1000),**detail))
    except Exception as exc:
        out.append(dict(stage=name,error_type=type(exc).__name__,duration_ms=round((time.monotonic()-start)*1000)))
print(json.dumps(out),flush=True)
