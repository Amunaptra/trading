"""One-shot READ ONLY Demo evidence. No settings write or reservation creation.

Executed in existing V4 manager environment. Endpoint allowlist enforced below;
never log raw client error URLs, credentials or entire account responses.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import time

from execution_layer_v4.src.binance_client import BinanceClient
from execution_layer_v4.src.successor_allocation_v2 import account_facts, _brackets

ROOT = Path('/srv/ai-server/trading')
DEMO = 'https://demo-fapi.binance.com'


class ReadOnlyDemoClient(BinanceClient):
    PATHS = frozenset(('/fapi/v2/account','/fapi/v3/positionRisk','/fapi/v2/positionRisk',
                      '/fapi/v1/openOrders','/fapi/v1/positionSide/dual','/fapi/v1/leverageBracket'))

    def _request(self, method, base, path, params=None, signed=False):
        if method != 'GET' or base != DEMO or path not in self.PATHS or not signed:
            raise RuntimeError('probe_only_authenticated_allowlisted_demo_reads')
        return super()._request(method,base,path,params,signed)


def main():
    settings = json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text())
    if settings.get('environment') != 'binance_futures_demo' or settings.get('base_url','').rstrip('/') != DEMO:
        raise RuntimeError('live_settings_not_demo')
    client = ReadOnlyDemoClient(dict(settings,private_get_retry=dict(attempts=1)))
    if not client.has_credentials():raise RuntimeError('existing_demo_credentials_unavailable')
    calls = dict(balance=client.account,positions=client.position_risk,entry_orders=client.open_orders,
        mode=lambda:client.signed_get('/fapi/v1/positionSide/dual'),
        brackets=lambda:client.signed_get('/fapi/v1/leverageBracket',{'symbol':'BTCUSDT'}))
    starts = {}
    def read(name, func):
        starts[name] = int(time.time()*1000)
        return func()
    with ThreadPoolExecutor(max_workers=5) as pool:
        tasks = {k:pool.submit(read,k,f) for k,f in calls.items()}
        results = {k:v.result() for k,v in tasks.items()}
    bad = {k:dict(ok=bool(v.get('ok')),http_status=v.get('http_status'))
           for k,v in results.items() if v.get('ok') is not True}
    now = int(time.time()*1000)
    proof = dict(recorded_at=datetime.now(timezone.utc).isoformat(),host='192.168.100.197',
        environment='binance_futures_demo',exchange_writes=0,reservations_created=0,
        read_results={k:dict(ok=bool(v.get('ok')),http_status=v.get('http_status')) for k,v in results.items()},
        read_ages_ms={k:now-v for k,v in starts.items()})
    if bad:
        proof.update(status='DEMO_READ_UNAVAILABLE',failed_reads=bad)
    else:
        account=results['balance']['data'];mode=results['mode']['data']
        snapshot=dict(environment='binance_futures_demo',complete=True,
            position_mode='ONE_WAY' if mode.get('dualSidePosition') is False else 'HEDGE',
            multi_assets_margin=account.get('multiAssetsMargin'),
            read_started_at_ms={k:starts[k] for k in ('positions','entry_orders','balance')},
            positions=results['positions']['data'],entry_orders=results['entry_orders']['data'],
            available_usdt=account['availableBalance'])
        # Report the actual completed reads even when their age prevents using
        # them for a capacity decision. Never relabel their timestamps as now.
        proof.update(reported_open_positions=[r['symbol'] for r in snapshot['positions']
            if r.get('positionAmt') not in ('0','0.0','0.00000000') and float(r.get('positionAmt','0')) != 0],
            reported_regular_order_count=len(snapshot['entry_orders']),
            reported_available_usdt=snapshot['available_usdt'],
            position_mode=snapshot['position_mode'],snapshot_eligible_for_reservation=False)
        data=results['brackets']['data']
        if isinstance(data,list):data=next(r for r in data if r['symbol']=='BTCUSDT')
        facts=dict(environment='binance_futures_demo',symbol='BTCUSDT',
            observed_at_ms=starts['brackets'],brackets=data['brackets'])
        try:
            occupied,available=account_facts(snapshot,now,not_before_ms=min(starts.values()))
            tiers=_brackets(facts,'BTCUSDT',now)
            proof.update(status='AUTHENTICATED_DEMO_READS_VERIFIED_NOT_AN_ENTRY_PERMISSION',
                position_mode=snapshot['position_mode'],occupied_symbols=sorted(occupied),
                occupied_count=len(occupied),available_usdt=str(available),bracket_symbol='BTCUSDT',
                bracket_count=len(tiers),first_bracket=tuple(str(v) for v in tiers[0]),
                snapshot_eligible_for_reservation=False)
        except (ValueError,KeyError,TypeError) as exc:
            proof.update(status='DEMO_FACT_CONTRACT_NOT_READY',reason=str(exc))
    (ROOT/'research_lab/reports/successor_demo_capacity_v2_readonly.json').write_text(json.dumps(proof,indent=2))
    print(json.dumps(proof,indent=2))


if __name__=='__main__':main()
