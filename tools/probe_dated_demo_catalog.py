"""One unsigned Demo exchangeInfo CLI probe, metadata only; no account access."""
from collections import Counter
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

BASE=Path(__file__).resolve().parents[1]
DEST=BASE/'data_lake/research/dated_basis_prebuild_20261016_local'


def summarize(payload):
    if not isinstance(payload,dict) or not isinstance(payload.get('symbols'),list) or type(payload.get('serverTime')) is not int:
        raise ValueError('exchange_metadata_schema')
    if len(payload['symbols'])>2500:
        raise ValueError('symbol_resource_bound')
    types=Counter(row.get('contractType','MISSING') for row in payload['symbols'])
    selected=[]
    for row in payload['symbols']:
        if row.get('baseAsset') in ('BTC','ETH') and row.get('quoteAsset')=='USDT' and row.get('contractType') in ('CURRENT_QUARTER','NEXT_QUARTER'):
            selected.append({k:row.get(k) for k in ('symbol','baseAsset','quoteAsset','marginAsset','contractType','status','deliveryDate','onboardDate')})
    return dict(server_time_ms=payload['serverTime'],symbol_count=len(payload['symbols']),contract_type_counts=dict(types),
                btc_eth_dated_instruments=selected,account_permissions_verified=False,
                spot_api_compatibility_verified=False,paired_execution_supported=False)


def main():
    DEST.mkdir(parents=True,exist_ok=True);target=DEST/'demo_metadata_probe_v1.json'
    if target.exists():
        raise ValueError('immutable_probe_exists')
    node=shutil.which('node');cli=Path('C:/Users/stech-pc2/AppData/Roaming/npm/node_modules/@binance/binance-cli/dist/index.mjs')
    if not node or not cli.is_file():
        raise ValueError('installed_cli')
    args=['request','GET','https://demo-fapi.binance.com/fapi/v1/exchangeInfo']
    result=dict(captured_at=datetime.now(timezone.utc).isoformat(),cli_arguments=args,
                implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                cli_invocations=1,exact_http_attempt_count_unknown=True,signed_requests=0,
                financial_writes=0,runtime_changes=0,qualification=False)
    try:
        done=subprocess.run([node,str(cli),*args],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=25)
        if done.returncode:
            result.update(status='UNKNOWN_TRANSPORT_OR_CLI_FAILURE',stderr=done.stderr.decode(errors='replace')[:1200])
        else:
            if len(done.stdout)>4*1024**2:
                raise ValueError('metadata_response_bound')
            summary=summarize(json.loads(done.stdout));raw_name='demo_exchange_info_cli.json'
            with (DEST/raw_name).open('xb') as out:
                out.write(done.stdout)
            result.update(status='METADATA_OBSERVED',raw_name=raw_name,raw_sha256=hashlib.sha256(done.stdout).hexdigest(),**summary)
    except subprocess.TimeoutExpired:
        result['status']='UNKNOWN_CLI_TIMEOUT_NO_OUTER_RETRY'
    with target.open('x') as out:
        json.dump(result,out,sort_keys=True,indent=2)
    print(json.dumps(result))


if __name__=='__main__':
    main()
