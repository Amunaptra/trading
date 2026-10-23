import copy
import json
from pathlib import Path
import pytest

from tools.analyze_aria_tp_execution_window_20261019 import analyze

def packet():
    return json.loads(Path('data_lake/research/successor_aria_tp_20261019T0923_v1/execution_window_v1.json').read_bytes())

def test_preplaced_tp_cash_matches_wide_ask_not_late_trigger():
    a=analyze(packet())
    assert a['trigger_to_child_ms']==1
    assert a['raw_trigger_reference_gross']=='2.9524500'
    assert a['actual_gross']=='0.6561000'
    assert a['fill_difference']=='-2.2963500'
    assert a['actual_net_excluding_funding']=='0.55803493'
    assert a['observed_ask_size_decrease']=='2187'
    assert a['ask']=='0.0446900'
    assert a['ask_cash_consistency_not_individual_fill_or_depth_proof']

def test_wrong_owned_exit_or_quote_witness_rejected():
    p=packet();bad=copy.deepcopy(p)
    bad['owner_record']['owner']['exit_order']['orderId']=1
    with pytest.raises((AssertionError,StopIteration)):analyze(bad)
    bad=copy.deepcopy(p)
    for r in bad['observations']:
        if r['record']['kind']=='received_demo_book':r['record']['event']['a']='0.0400000'
    with pytest.raises(AssertionError):analyze(bad)
