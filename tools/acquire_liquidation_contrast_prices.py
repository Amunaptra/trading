"""Fixed9-day/two-asset official5m archives, no exchange API or order access."""
import csv
from datetime import datetime,timedelta,timezone
import hashlib
import io
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/liquidation_causal_contrast_20261016')
PREFIX='https://data.binance.vision/data/futures/um/daily/klines/'
DEST=ROOT/'data_lake/research/liquidation_forward_measurement_v2/contrast_20261016_price_cache'


def audit_day(payload,symbol,day):
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        names=[n for n in archive.infolist() if not n.is_dir()]
        if len(names)!=1 or names[0].filename!=f'{symbol}-5m-{day}.csv' or names[0].file_size>4*1024**2:raise ValueError('bounded_expected_csv')
        stamps=[]
        with archive.open(names[0]) as stream:
            reader=csv.DictReader(io.TextIOWrapper(stream,encoding='utf-8-sig'))
            for row in reader:
                stamp=int(row['open_time']);close=int(row['close_time'])
                if stamp%300000 or close!=stamp+299999 or datetime.fromtimestamp(stamp/1000,timezone.utc).strftime('%Y-%m-%d')!=day:raise ValueError('day_5m_boundary')
                prices=[float(row[k]) for k in ['open','high','low','close']]
                if any(not math.isfinite(v) or v<=0 for v in prices) or prices[2]>min(prices[0],prices[3]) or prices[1]<max(prices[0],prices[3]):raise ValueError('finite_ohlc')
                if stamps and stamp<=stamps[-1]:raise ValueError('ordered_unique_price_rows')
                stamps.append(stamp)
        if not stamps:raise ValueError('nonempty_price_day')
        return dict(rows=len(stamps),first_open_ms=stamps[0],last_open_ms=stamps[-1],
                    missing_internal_bars=sum((b-a)//300000-1 for a,b in zip(stamps,stamps[1:])))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


def main():
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--protocol',type=Path,required=True)
    parser.add_argument('--manifest',type=Path,required=True);args=parser.parse_args()
    if args.manifest.resolve().parent!=STAGE:raise ValueError('cold_manifest')
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    protocol_sha=sha(args.protocol);impl_sha=sha(Path(__file__))
    if args.manifest.exists():
        state=json.loads(args.manifest.read_bytes())
        if state['protocol_sha256']!=protocol_sha or state['implementation_sha256']!=impl_sha:raise ValueError('resume_identity')
    else:state=dict(protocol_sha256=protocol_sha,implementation_sha256=impl_sha,files={},cdn_requests=0,
                   runtime_authority='NONE',exchange_requests=0,financial_writes=0,runtime_changes=0)
    def save():
        pending=args.manifest.with_suffix('.pending')
        with pending.open('w') as stream:json.dump(state,stream,sort_keys=True,indent=2)
        pending.replace(args.manifest)
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    def get(url,cap):
        if not url.startswith(PREFIX) or state['cdn_requests']>=80:raise ValueError('fixed_cdn_request_budget')
        state['cdn_requests']+=1;save()
        try:
            with opener.open(urllib.request.Request(url,headers={'User-Agent':'gravity-cold-fdd-context/1'}),timeout=15) as response:
                body=response.read(cap+1)
                if len(body)>cap:raise ValueError('bounded_download')
                return response.status,body
        except urllib.error.HTTPError as exc:return exc.code,b''
    sys.path.insert(0,str(ROOT));from research_lab.alpha_program_v1.acquire_official_funding import parse_checksum
    state['state']='RUNNING';save()
    try:
        for symbol in ['BTCUSDT','ETHUSDT']:
            for offset in range(9):
                day=(datetime(2026,10,7,tzinfo=timezone.utc)+timedelta(days=offset)).strftime('%Y-%m-%d')
                name=f'{symbol}-5m-{day}.zip';url=PREFIX+f'{symbol}/5m/{name}'
                if name in state['files']:
                    item=state['files'][name]
                    if item['status']=='VERIFIED' and sha(Path(item['path']))!=item['sha256']:raise ValueError('completed_source_drift')
                    continue
                code,text=get(url+'.CHECKSUM',4096)
                if code==404:state['files'][name]=dict(status='UNAVAILABLE_CHECKSUM',url=url);save();continue
                if code!=200:raise ValueError('checksum_http_'+str(code))
                expected=parse_checksum(text,name);target=DEST/symbol/name
                if target.exists():body=target.read_bytes()
                else:
                    code,body=get(url,2*1024**2)
                    if code==404:state['files'][name]=dict(status='UNAVAILABLE_ARCHIVE',url=url);save();continue
                    if code!=200:raise ValueError('archive_http_'+str(code))
                if hashlib.sha256(body).hexdigest()!=expected:raise ValueError('official_checksum')
                if sum(f.get('bytes',0) for f in state['files'].values())+len(body)>32*1024**2:raise ValueError('total32MiB')
                audit=audit_day(body,symbol,day)
                if not target.exists():
                    target.parent.mkdir(parents=True,exist_ok=True)
                    fd,temp=tempfile.mkstemp(prefix=name+'.partial-',dir=target.parent);part=Path(temp)
                    try:
                        with os.fdopen(fd,'wb') as stream:stream.write(body);stream.flush();os.fsync(stream.fileno())
                        os.link(part,target)
                    finally:part.unlink(missing_ok=True)
                state['files'][name]=dict(status='VERIFIED',symbol=symbol,day=day,path=str(target),sha256=expected,bytes=len(body),url=url,**audit)
                save();print(json.dumps(dict(verified_files=sum(f['status']=='VERIFIED' for f in state['files'].values()),total_files=18)),flush=True)
        state['state']='COMPLETE' if all(f['status']=='VERIFIED' for f in state['files'].values()) else 'COMPLETE_WITH_UNAVAILABLE';save()
        print(json.dumps(dict(state=state['state'],files=len(state['files']),cdn_requests=state['cdn_requests'],bytes=sum(f.get('bytes',0) for f in state['files'].values()))))
    except Exception as exc:state.update(state='FAILED',error=repr(exc));save();raise


if __name__=='__main__':main()
