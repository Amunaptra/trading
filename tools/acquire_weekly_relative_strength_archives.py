"""Bounded resumable cold CDN acquisition. No Binance trading API or keys."""
import argparse
import csv
from datetime import datetime,timezone
import hashlib
import io
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/weekly_relative_strength_20261016')
DEST=ROOT/'data_lake/research/weekly_relative_strength_v1/official_archives_v1'
BASE='https://data.binance.vision/data/futures/um/monthly/'


def safe_url(url):
    parsed=urllib.parse.urlsplit(url)
    if not url.startswith(BASE) or parsed.scheme!='https' or parsed.netloc!='data.binance.vision' or parsed.query or parsed.fragment:
        raise ValueError('official_cdn_only')
    if any(p in ('.','..') for p in parsed.path.split('/')):raise ValueError('no_path_traversal')
    return urllib.parse.urlunsplit(('https',parsed.netloc,urllib.parse.quote(parsed.path,safe='/'),'', ''))


def archive_audit(body,task):
    sys.path.insert(0,str(ROOT))
    from research_lab.alpha_program_v1.acquire_official_funding import audit_funding_zip
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        files=[f for f in archive.infolist() if not f.is_dir()]
        if len(files)!=1 or not 0<files[0].file_size<=4*1024**2:raise ValueError('bounded_single_csv')
        if files[0].filename!=Path(task['relative_path']).with_suffix('.csv').name:raise ValueError('csv_member_identity')
        if task['kind']=='fundingRate':
            audit=audit_funding_zip(body,task['symbol'],task['month'])
            return dict(row_count=audit.row_count,first_timestamp=audit.first_timestamp,
                        last_timestamp=audit.last_timestamp,interval_hours=list(audit.interval_hours))
        if task['kind']!='klines':raise ValueError('known_archive_kind')
        stamps=[];last_close=None
        with archive.open(files[0]) as stream:
            reader=csv.DictReader(io.TextIOWrapper(stream,encoding='utf-8-sig'))
            required=['open_time','open','high','low','close','volume','close_time','quote_volume','count','taker_buy_volume','taker_buy_quote_volume','ignore']
            if reader.fieldnames!=required:raise ValueError('hourly_header')
            for row in reader:
                timestamp=int(row['open_time']);last_close=int(row['close_time'])
                if timestamp%3600000 or last_close!=timestamp+3599999:raise ValueError('hourly_boundary')
                if datetime.fromtimestamp(timestamp/1000,timezone.utc).strftime('%Y-%m')!=task['month']:raise ValueError('archive_month')
                prices=[float(row[k]) for k in ['open','high','low','close']]
                if any(not math.isfinite(p) or p<=0 for p in prices):raise ValueError('finite_positive_price')
                if prices[2]>min(prices[0],prices[3]) or prices[1]<max(prices[0],prices[3]):raise ValueError('ohlc_geometry')
                if any(not math.isfinite(float(row[k])) or float(row[k])<0 for k in ['volume','quote_volume','count','taker_buy_volume','taker_buy_quote_volume']):raise ValueError('finite_nonnegative_activity')
                if stamps and timestamp<=stamps[-1]:raise ValueError('ordered_unique_hourly_rows')
                stamps.append(timestamp)
        if not stamps:raise ValueError('nonempty_hourly_archive')
        return dict(row_count=len(stamps),first_open_time=stamps[0],last_close_time=last_close,
                    missing_internal_hours=sum((b-a)//3600000-1 for a,b in zip(stamps,stamps[1:])))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--manifest',type=Path,required=True);args=parser.parse_args()
    if args.manifest.resolve().parent!=STAGE:raise ValueError('cold_manifest_only')
    plan=json.loads(args.plan.read_bytes());plan_sha=hashlib.sha256(args.plan.read_bytes()).hexdigest()
    impl_sha=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    if plan['workers']!=1 or plan['task_count']!=len(plan['tasks']) or plan['task_count']>1000:raise ValueError('frozen_scope')
    if args.manifest.exists():
        state=json.loads(args.manifest.read_bytes())
        if state['plan_sha256']!=plan_sha or state['implementation_sha256']!=impl_sha:raise ValueError('resume_identity')
    else:
        state=dict(plan_sha256=plan_sha,implementation_sha256=impl_sha,files={},cdn_requests=0,
                   runtime_authority='NONE',exchange_api_requests=0,financial_writes=0,
                   started_at=datetime.now(timezone.utc).isoformat())
    def save():
        state['updated_at']=datetime.now(timezone.utc).isoformat()
        pending=args.manifest.with_suffix('.pending')
        with pending.open('w',encoding='utf-8') as stream:json.dump(state,stream,sort_keys=True,indent=2)
        pending.replace(args.manifest)
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    def get(url,limit):
        if state['cdn_requests']>=plan['max_cdn_requests']:raise ValueError('request_budget')
        state['cdn_requests']+=1;save()
        try:
            request=urllib.request.Request(safe_url(url),headers={'User-Agent':'gravity-cold-weekly-source/1'})
            with opener.open(request,timeout=15) as response:
                payload=response.read(limit+1)
                if len(payload)>limit:raise ValueError('response_byte_bound')
                return response.status,payload
        except urllib.error.HTTPError as exc:
            return exc.code,b''
    state['state']='RUNNING';save()
    try:
        sys.path.insert(0,str(ROOT))
        from research_lab.alpha_program_v1.acquire_official_funding import parse_checksum
        for index,task in enumerate(plan['tasks']):
            relative=task['relative_path'];target=DEST/relative
            if not target.resolve().is_relative_to(DEST.resolve()) or task['url']!=BASE+relative:raise ValueError('bounded_target')
            if relative in state['files']:
                prior=state['files'][relative]
                if prior['status']=='VERIFIED' and hashlib.sha256(Path(prior['path']).read_bytes()).hexdigest()!=prior['sha256']:raise ValueError('completed_file_drift')
                continue
            name=Path(relative).name
            code,checksum=get(task['url']+'.CHECKSUM',4096)
            if code==404:
                state['files'][relative]=dict(status='UNAVAILABLE_CHECKSUM',checksum_http_status=code);save();continue
            if code!=200:raise ValueError('checksum_http_'+str(code))
            expected=parse_checksum(checksum,name)
            existing=ROOT/'data_lake/raw/binance_um/monthly'/relative
            source=target if target.is_file() else existing if existing.is_file() else None
            if source:
                if source.stat().st_size>plan['max_file_bytes']:raise ValueError('existing_file_byte_bound')
                body=source.read_bytes();origin='EXISTING_VERIFIED'
            else:
                code,body=get(task['url'],plan['max_file_bytes'])
                if code==404:
                    state['files'][relative]=dict(status='UNAVAILABLE_ARCHIVE',http_status=code,checksum_sha256=expected);save();continue
                if code!=200:raise ValueError('archive_http_'+str(code))
                origin='DOWNLOADED'
            if hashlib.sha256(body).hexdigest()!=expected:raise ValueError('checksum_conflict:'+relative)
            total=sum(f.get('bytes',0) for f in state['files'].values())+len(body)
            if total>plan['max_total_bytes']:raise ValueError('total_byte_bound')
            audit=archive_audit(body,task)
            if source is None:
                target.parent.mkdir(parents=True,exist_ok=True)
                fd,temporary=tempfile.mkstemp(prefix=name+'.download-',dir=target.parent)
                part=Path(temporary)
                try:
                    with os.fdopen(fd,'wb') as stream:
                        stream.write(body);stream.flush();os.fsync(stream.fileno())
                    os.link(part,target)  # Atomic no-overwrite publication.
                finally:part.unlink(missing_ok=True)
                source=target
            state['files'][relative]=dict(status='VERIFIED',origin=origin,path=str(source),url=task['url'],
                sha256=expected,bytes=len(body),checksum_http_status=200,**audit)
            save()
            if (index+1)%20==0:print(json.dumps(dict(processed=len(state['files']),total=plan['task_count'],requests=state['cdn_requests'])),flush=True)
            time.sleep(.05)
        state['state']='COMPLETE' if all(f['status']=='VERIFIED' for f in state['files'].values()) else 'COMPLETE_WITH_UNAVAILABLE'
        save()
        print(json.dumps(dict(state=state['state'],processed=len(state['files']),verified=sum(f['status']=='VERIFIED' for f in state['files'].values()),
            cdn_requests=state['cdn_requests'],bytes=sum(f.get('bytes',0) for f in state['files'].values()))),flush=True)
    except Exception as exc:
        state.update(state='FAILED',error_type=type(exc).__name__,error=str(exc));save();raise


if __name__=='__main__':main()
