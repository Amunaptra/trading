"""Read-only completion audit: deployed repairs versus still-original source."""
import hashlib
import json
from pathlib import Path
import time

ROOT=Path('/srv/ai-server/trading')
PINS={
 'research_lab/cpc_successor_v1/entry_window_v2.py':'c9b35268a6e98282695ce99751c952a54bd7ac860bdbce2f2e6b5e30f1690224',
 'execution_layer_v4/src/successor_demo_binding_v2.py':'1a62403a1305a457410c5877b43c74f1f6671a44f07357ff560a33a4a644f176',
 'execution_layer_v4/src/successor_reservations_v2.py':'25a4610a07f6bf6d018d9727b8309cc76c79c418a731a61d28dd9db9c465be15',
 'execution_layer_v4/src/successor_dispatch_v2.py':'fe2cb84bd79b4fcb53ebf3d50ee20b84a1994e3053c8f897893c990808efb960',
 'execution_layer_v4/config/settings.json':'a5e4ec6ba92718bd3bf5ebc228271b4e56cf84315c8a61c202c0fed526fa8690',
 'execution_layer_v4/config/successor_demo_activation_v2.json':'450011f3625b405666493d70158386d1894ec70c13d4f92cb14b585f5052ed1a',
}


def main():
    observed={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in PINS}
    path=ROOT/'execution_layer_v4/runtime/successor_demo_consumer_v2.json'
    if path.stat().st_size>4*1024**2:raise ValueError('bounded_runtime')
    state=json.loads(path.read_text());now=int(time.time()*1000)
    expected=['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(ROOT)]
    pids=[]
    for p in Path('/proc').iterdir():
        if not p.name.isdigit():continue
        try:args=(p/'cmdline').read_bytes().decode().rstrip('\0').split('\0')
        except (OSError,UnicodeError):continue
        if args==expected:pids.append(int(p.name))
    print(json.dumps(dict(observed_at_ms=now,financial_source_pins=observed,pins_match=observed==PINS,
        exact_consumer_pids=pids,state=state['state'],orders_enabled=state['orders_enabled'],
        status_age_ms=now-state['generated_at_ms'],epoch=state['counters']['started_at_ms'],
        original_geometric_source_still_deployed=observed['research_lab/cpc_successor_v1/entry_window_v2.py']==PINS['research_lab/cpc_successor_v1/entry_window_v2.py'],
        no_source_economic_replacement_asserted=True,source_root_remedy_complete=False,
        exchange_requests=0,runtime_changes=0,financial_writes=0),sort_keys=True))


if __name__=='__main__':main()
