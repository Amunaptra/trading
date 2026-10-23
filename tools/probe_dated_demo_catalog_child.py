"""One anonymous fallback metadata GET in the existing Demo DNS context."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

STAGE=Path('/tmp/dated_basis_prebuild_20261016')
CHILD='''
import json,requests
from execution_layer_v4.src.successor_demo_dns_v2 import DemoDNSAdapter,DemoResolver
base='https://demo-fapi.binance.com'
s=requests.Session();s.trust_env=False
s.mount(base+'/',DemoDNSAdapter(DemoResolver()))
try:
    r=s.get(base+'/fapi/v1/exchangeInfo',timeout=(3,8),allow_redirects=False)
    if len(r.content)>4*1024**2:raise ValueError('metadata_response_bound')
    print(json.dumps(dict(http_status=r.status_code,payload=r.json() if r.status_code==200 else None)))
finally:s.close()
'''


def main():
    sys.path.insert(0,str(STAGE))
    from tools.probe_dated_demo_catalog import summarize
    target=STAGE/'dated_demo_metadata_fallback_20261016_v1.json'
    if target.exists():
        raise ValueError('immutable_fallback_exists')
    done=subprocess.run(['docker','exec','-i','-w','/srv/ai-server/trading',
                         'ix-trading-v4-manager-1','python','-B','-'],input=CHILD.encode(),
                        stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
    if done.returncode or len(done.stdout)>5*1024**2:
        raise RuntimeError('metadata_child_failed:'+str(done.returncode))
    response=json.loads(done.stdout)
    result=dict(captured_at=datetime.now(timezone.utc).isoformat(),http_status=response['http_status'],
                implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                cli_failure_evidence_sha256=hashlib.sha256((STAGE/'demo_metadata_probe_v1.json').read_bytes()).hexdigest(),
                anonymous_demo_gets=1,signed_requests=0,financial_writes=0,runtime_changes=0,
                authority='METADATA_ONLY_NOT_EXECUTION_OR_ECONOMIC_QUALIFICATION')
    if response['http_status']==200:
        result.update(status='METADATA_OBSERVED',**summarize(response['payload']))
        raw=json.dumps(response['payload'],sort_keys=True,separators=(',',':')).encode()
        with (STAGE/'dated_demo_exchange_info_payload_20261016_v1.json').open('xb') as stream:
            stream.write(raw)
        result['payload_sha256']=hashlib.sha256(raw).hexdigest()
    else:
        result['status']='UNKNOWN_HTTP_RESPONSE_NO_RETRY'
    with target.open('x') as stream:
        json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps(result))


if __name__=='__main__':
    main()
