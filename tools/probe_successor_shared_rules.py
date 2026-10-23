"""Read-only staged A/B preparation; never an order/ten-fill acceptance test."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import time

from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport


class ReadOnlyTransport(DemoTransport):
    def _request(self,method,*args,**kwargs):
        if method.upper()!='GET':raise RuntimeError('probe_cannot_write')
        return super()._request(method,*args,**kwargs)


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--proof',required=True,type=Path)
    args=parser.parse_args()
    root=Path('/srv/ai-server/trading');stage=Path('/tmp/successor_shared_rules_stage')
    proof=json.loads(args.proof.read_text())
    rel='execution_layer_v4/successor_demo_gateway_v2.py';candidate=stage/Path(rel).name
    if (proof.get('passed') is not True or proof.get('tests')!=244 or proof.get('skips')!=0
            or proof.get('exchange_writes')!=0 or sha(candidate)!=proof['hashes'][rel]):
        raise ValueError('exact_staged_gateway_required')
    canonical_before=sha(root/rel)
    spec=importlib.util.spec_from_file_location('execution_layer_v4._staged_rules_probe',candidate)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    module.DemoTransport=ReadOnlyTransport
    membership=json.loads((root/'research_lab/config/cpc_successor_coverage_membership_full_universe.json').read_text())
    compatible=set(membership['demo_compatible_symbols'])
    preferred=['BTCUSDT','ETHUSDT','BNBUSDT','SOLUSDT','XRPUSDT','ADAUSDT','AVAXUSDT','LINKUSDT','DOTUSDT','LTCUSDT']
    symbols=[symbol for symbol in preferred if symbol in compatible]
    symbols+=(sorted(compatible-set(symbols)))[:10-len(symbols)]
    if len(symbols)!=10:raise ValueError('ten_compatible_symbols_required')
    settings=json.loads((root/'execution_layer_v4/config/settings.json').read_text())
    results=[]
    for shared in (False,True):
        gateway=module.DemoGateway(settings)
        start=time.monotonic();prepared=module.milliseconds();deadline=prepared+14000
        rules=gateway.start_shared_rules(not_before_ms=prepared,deadline_ms=deadline) if shared else None
        def read(symbol):
            began=time.monotonic()
            try:
                result=gateway.prerequisites(symbol,deadline_ms=deadline,shared_rules=rules)
                return dict(symbol=symbol,ok=result['rules']['symbol']==symbol,
                    duration_ms=round((time.monotonic()-began)*1000))
            except Exception as exc:
                return dict(symbol=symbol,ok=False,error_type=type(exc).__name__,
                    duration_ms=round((time.monotonic()-began)*1000))
        try:
            with ThreadPoolExecutor(max_workers=10 if shared else 2) as pool:rows=list(pool.map(read,symbols))
            results.append(dict(mode='SHARED_RULES_10_OUTER' if shared else 'INDIVIDUAL_RULES_2_OUTER',
                elapsed_ms=round((time.monotonic()-start)*1000),symbols=rows,
                logical_metadata_gets=21 if shared else 30,transport_metrics=gateway.client.read_metrics()))
        finally:gateway.pool.shutdown(wait=True,cancel_futures=True)
    if sha(root/rel)!=canonical_before:raise ValueError('canonical_source_changed_during_probe')
    report=dict(at_utc=datetime.now(timezone.utc).isoformat(),exchange_writes=0,
        scope='READ_ONLY_METADATA_PREPARATION_NOT_ORDER_THROUGHPUT',
        staged_sha256=sha(candidate),canonical_unchanged=True,cohort_size=10,
        account_configuration_entry_and_protection_not_measured=True,results=results)
    path=root/'research_lab/reports'/('successor_shared_rules_probe_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    path.write_text(json.dumps(report,indent=2));print(json.dumps(dict(report=str(path),**report)),flush=True)


if __name__=='__main__':main()
