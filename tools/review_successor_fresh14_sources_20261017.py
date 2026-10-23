"""Original14 source timeline, preserving both venue and measurement roles."""
from pathlib import Path
import sys
import json
import hashlib
from decimal import Decimal as D

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_cash_contract_20261016')
OLD = Path('/tmp/successor_impulse_origin_20261010')
sys.path.insert(0, str(ROOT))
import tools
tools.__path__ = [str(STAGE / 'tools'), str(OLD / 'tools'), *tools.__path__]
import research_lab.cpc_successor_v1 as research
research.__path__ = [str(OLD / 'research_lab/cpc_successor_v1'), *research.__path__]
from fresh14_source_analyzer import analyze

inputs = dict(source=STAGE/'successor_fresh14_sources_20261017_complete_v1.json',
              snapshot=OLD/'successor_current_loss_delta_20261017_v1.json',
              review=OLD/'successor_fresh_closure_attribution_20261017_v1.json',
              policy=ROOT/'research_lab/config/cpc_successor_entry_window_v2.json')
raw = {key: path.read_bytes() for key, path in inputs.items()}
pins = {key: hashlib.sha256(value).hexdigest() for key, value in raw.items()}
expected_pins = dict(snapshot='d33b51ae7bf2976a26a5459883125b459f68d4ba803725e0b95d5b8ba02fd15f',
                     review='b1befb62aa1de9594459e7bbe468fc89380d07f3b28d9aa302579ce2c39b2c05',
                     policy='5567657975b32079730088fe1fa197fbf97dc74dbddfcf65c546d59c75a8362c')
if any(pins[key] != value for key, value in expected_pins.items()):
    raise ValueError('input_identity')
data = {key: json.loads(value) for key, value in raw.items()}
if any(data['source'][key+'_sha256'] != pins[key] for key in ('snapshot', 'review')):
    raise ValueError('source_parent_identity')
result = analyze(data['source'], data['snapshot'], data['review'], data['policy'], expected=14)
for row in result['rows']:
    side = D(1 if row['side']=='long' else -1)
    bar = row['original_signal_bar']
    row['public_last_signal_close'] = str(bar['close'])
    row['public_entry_book_vwap'] = row['reference']
    row['public_book_vs_last_signed_difference'] = str(side*(D(row['reference'])-D(str(bar['close']))))
    row['quote_vs_last_is_not_tick_path_proof'] = True
    row['demo_fill_vs_public_reference_is_not_latency_attribution'] = True
    row['closed_bar_to_entry_ms'] = row['entry_fill_ms']-row['signal_close_ms']
    row['pre_fill_subsecond_public_path_observed'] = False
result.update(input_sha256=pins, whole_population_retained=True,
              intrabar_reversal_cause_proved=False, new_strategy_or_filter=False)
output = STAGE/'successor_fresh14_source_review_20261017_v1.json'
with output.open('x') as stream:
    json.dump(result, stream, sort_keys=True, indent=2)
print(json.dumps({key: value for key, value in result.items() if key != 'rows'}))
for row in result['rows']:
    print(json.dumps({key: row[key] for key in ('symbol','side','outcome','contract',
                     'direction_body','closed_bar_to_entry_ms','public_book_vs_last_signed_difference')}))
