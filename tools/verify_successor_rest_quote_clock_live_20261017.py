"""Installed-code/status verification and one unsigned BTC book read; no orders."""
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path('/srv/ai-server/trading')
sys.path.insert(0,str(ROOT))
from execution_layer_v4.successor_demo_gateway_v2 import DemoGateway

status=json.loads((ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json').read_text())
expected=['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(ROOT)]
pids=[]
for proc in Path('/proc').iterdir():
    if not proc.name.isdigit():continue
    try:args=(proc/'cmdline').read_bytes().decode().rstrip('\0').split('\0')
    except (OSError,UnicodeError):continue
    if args==expected:pids.append(int(proc.name))
settings=json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text())
gateway=DemoGateway(settings)
try:
    quote=gateway.market('BTCUSDT',max_age_ms=2000)
finally:
    gateway.pool.shutdown(wait=True)
files=('execution_layer_v4/successor_demo_gateway_v2.py','execution_layer_v4/src/successor_demo_quotes_v2.py',
       'research_lab/cpc_successor_v1/entry_window_v2.py','execution_layer_v4/config/settings.json',
       'execution_layer_v4/config/successor_demo_activation_v2.json')
result=dict(observed_at_ms=int(time.time()*1000),exact_consumer_pids=pids,
    status_generated_at_ms=status['generated_at_ms'],status_age_ms=int(time.time()*1000)-status['generated_at_ms'],
    consumer_started_at_ms=status.get('counters',{}).get('started_at_ms'),
    state=status['state'],orders_enabled=status['orders_enabled'],demo_quotes=status.get('demo_quotes'),
    active_reservations=status.get('active_reservations'),
    live_sha256={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in files},
    quote=quote,unsigned_requests=1,signed_requests=0,exchange_writes=0)
if len(pids)!=1 or result['status_age_ms']>10000:raise ValueError('new_fresh_consumer_not_verified')
if quote['observed_at_ms']!=quote['exchange_transaction_at_ms']:raise ValueError('wrong_quote_clock')
print(json.dumps(result,sort_keys=True))
