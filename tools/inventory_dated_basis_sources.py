"""Four bounded archive-catalog reads; no price ingestion, returns or orders."""
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

STAGE=Path('/tmp/dated_basis_prebuild_20261016')
ROOT=Path('/mnt/SlotEng/Project/trading')
CATALOG='https://s3-ap-northeast-1.amazonaws.com/data.binance.vision'


def parse_listing(raw,prefix,kind,symbol):
    if len(raw)>2*1024**2:
        raise ValueError('catalog_bound')
    root=ET.fromstring(raw)
    local=lambda node:node.tag.rsplit('}',1)[-1]
    values=lambda name:[n.text for n in root.iter() if local(n)==name]
    if values('Prefix')[0]!=prefix or values('IsTruncated') not in (['false'],['true']):
        raise ValueError('listing_identity')
    if kind=='dated':
        names=[]
        for node in root:
            if local(node)=='CommonPrefixes':
                value=next(n.text for n in node if local(n)=='Prefix')
                if not value.startswith(prefix) or not re.fullmatch(symbol+r'_\d{6}/',value.split('/')[-2]+'/'):
                    raise ValueError('dated_catalog_identity')
                names.append(value.split('/')[-2])
    else:
        names=[n.text for n in root.iter() if local(n)=='Key' and n.text.endswith('.zip')]
        if any(not name.startswith(prefix) or not re.fullmatch(symbol+r'-1h-\d{4}-\d{2}\.zip',name.split('/')[-1]) for name in names):
            raise ValueError('spot_catalog_identity')
    if len(set(names))!=len(names):
        raise ValueError('duplicate_catalog_entry')
    return dict(complete=values('IsTruncated')==['false'],names=sorted(names),count=len(names))


def main():
    STAGE.mkdir(parents=True,exist_ok=True)
    output=STAGE/'dated_basis_catalog_inventory_20261016_v1.json'
    if output.exists():
        raise ValueError('immutable_inventory_exists')
    rows=[]
    for symbol in ('BTCUSDT','ETHUSDT'):
        for kind,prefix in [('dated',f'data/futures/um/monthly/klines/{symbol}_'),
                            ('spot',f'data/spot/monthly/klines/{symbol}/1h/')]:
            url=CATALOG+'?'+urllib.parse.urlencode(dict(delimiter='/',prefix=prefix,**{'max-keys':1000}))
            request=urllib.request.Request(url,headers={'User-Agent':'trading-cold-readiness/1'})
            with urllib.request.urlopen(request,timeout=15) as response:
                if response.status!=200 or response.url!=url:
                    raise ValueError('catalog_status_or_redirect')
                raw=response.read(2*1024**2+1)
            result=parse_listing(raw,prefix,kind,symbol)
            name=f'{symbol}_{kind}_catalog.xml'
            with (STAGE/name).open('xb') as stream:
                stream.write(raw)
            rows.append(dict(symbol=symbol,kind=kind,url=url,raw_name=name,raw_sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),**result))
    existing=[]
    base=ROOT/'data_lake/raw/binance_um/monthly/klines'
    if base.exists():
        existing=sorted(p.name for p in base.iterdir() if p.is_dir() and re.fullmatch(r'(BTC|ETH)USDT_\d{6}',p.name))
    result=dict(captured_at=datetime.now(timezone.utc).isoformat(),rows=rows,existing_dated_raw_directories=existing,
                implementation_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                catalog_requests=4,trading_api_requests=0,price_archives_downloaded=0,
                economic_measurement=False,live_changes=0,financial_writes=0,qualification=False)
    with output.open('x') as stream:
        json.dump(result,stream,sort_keys=True,indent=2)
    print(json.dumps({**{k:v for k,v in result.items() if k!='rows'},'catalog_counts':[{k:r[k] for k in ('symbol','kind','count','complete')} for r in rows]}))


if __name__=='__main__':
    main()
