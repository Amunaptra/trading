"""Bounded resumable anonymous official CDN acquisition; no exchange API/key."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import zipfile

SYMBOLS=('ADAUSDT','XRPUSDT','AVAXUSDT','BNBUSDT','LINKUSDT','DOGEUSDT','BTCUSDT','SUIUSDT','SOLUSDT','ETHUSDT')
MONTHS=tuple(f'2025-{m:02}' for m in range(2,13))+('2026-01',)
BASE='https://data.binance.vision/data/futures/um/monthly/klines'
FILE_CAP=64*1024**2
ALL_CAP=1024**3


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()


def checksum(text,name):
    parts=text.strip().split()
    if len(parts)!=2 or not re.fullmatch('[0-9a-fA-F]{64}',parts[0]) or parts[1].lstrip('*')!=name:
        raise ValueError('checksum_format_or_filename')
    return parts[0].lower()


def verify_zip(path):
    with zipfile.ZipFile(path) as z:
        members=[m for m in z.infolist() if not m.is_dir()]
        if len(members)!=1 or members[0].file_size>128*1024**2:raise ValueError('zip_member_bound')
        with z.open(members[0]) as f:
            line=f.readline(4097)
            if len(line)>4096:raise ValueError('csv_header_bound')
            fields=line.decode('utf-8').strip().split(',')
            if not {'open_time','close_time','open','high','low','close','quote_volume'}.issubset(fields):
                raise ValueError('usd_m_header')


def main():
    import requests
    p=argparse.ArgumentParser()
    p.add_argument('--root',type=Path,required=True);p.add_argument('--manifest',type=Path,required=True)
    a=p.parse_args();root=a.root.resolve();manifest=a.manifest.resolve()
    if root!=Path('/mnt/SlotEng/Project/trading') or manifest.parent!=Path('/tmp/successor_impulse_origin_20261010'):
        raise ValueError('cold_authority_paths')
    if manifest.exists():
        state=json.loads(manifest.read_bytes())
        if state['symbols']!=list(SYMBOLS) or state['months']!=list(MONTHS):raise ValueError('resume_scope')
    else:
        state=dict(symbols=list(SYMBOLS),months=list(MONTHS),files={},cdn_requests=0,exchange_api_requests=0,
            runtime_authority='NONE',financial_writes=0,started_at=datetime.now(timezone.utc).isoformat())
    def save():
        state['updated_at']=datetime.now(timezone.utc).isoformat()
        pending=manifest.with_suffix('.pending')
        with pending.open('w',encoding='utf-8') as f:json.dump(state,f,sort_keys=True,indent=2)
        pending.replace(manifest)
    session=requests.Session();session.trust_env=False
    session.headers['User-Agent']='gravity-cold-archive-audit/1'
    def get(url):
        if not url.startswith(BASE+'/'):raise ValueError('cdn_only')
        state['cdn_requests']+=1
        r=session.get(url,stream=True,timeout=(5,30),allow_redirects=False)
        if r.status_code!=200:
            r.close();raise ValueError('cdn_http_'+str(r.status_code))
        return r
    state['state']='RUNNING';save()
    try:
        for symbol in SYMBOLS:
            for month in MONTHS:
                name=f'{symbol}-1m-{month}.zip';url=f'{BASE}/{symbol}/1m/{name}'
                target=root/'data_lake/raw/binance_um/monthly/klines'/symbol/'1m'/name
                if name in state['files']:
                    prior=state['files'][name]
                    if not target.is_file() or sha(target)!=prior['sha256']:raise ValueError('completed_archive_drift')
                    continue
                with get(url+'.CHECKSUM') as r:
                    buf=b''
                    for b in r.iter_content(1024):
                        buf+=b
                        if len(buf)>4096:raise ValueError('checksum_bound')
                    expected=checksum(buf.decode('utf-8'),name)
                total=sum(f['bytes'] for f in state['files'].values())
                if target.exists():
                    if target.stat().st_size>FILE_CAP or sha(target)!=expected:raise ValueError('existing_archive_conflict')
                    verify_zip(target);size=target.stat().st_size
                else:
                    target.parent.mkdir(parents=True,exist_ok=True)
                    fd,temporary=tempfile.mkstemp(prefix=name+'.download-',dir=target.parent)
                    part=Path(temporary);h=hashlib.sha256();size=0
                    with os.fdopen(fd,'wb') as out,get(url) as r:
                        for b in r.iter_content(65536):
                            if not b:continue
                            size+=len(b)
                            if size>FILE_CAP or total+size>ALL_CAP:raise ValueError('download_byte_bound')
                            h.update(b);out.write(b)
                    if h.hexdigest()!=expected:raise ValueError('download_checksum')
                    verify_zip(part)
                    if target.exists():raise ValueError('concurrent_target_creation')
                    part.rename(target)
                if total+size>ALL_CAP:raise ValueError('total_byte_bound')
                state['files'][name]=dict(path=str(target),url=url,sha256=expected,bytes=size)
                save()
            print(json.dumps(dict(symbol=symbol,completed_files=len(state['files']),
                bytes=sum(f['bytes'] for f in state['files'].values()),cdn_requests=state['cdn_requests'])),flush=True)
        state['state']='COMPLETE';state['completed_at']=datetime.now(timezone.utc).isoformat();save()
        print(json.dumps(dict(state=state['state'],files=len(state['files']),cdn_requests=state['cdn_requests'],
            exchange_api_requests=0,bytes=sum(f['bytes'] for f in state['files'].values()))),flush=True)
    except Exception as exc:
        state['state']='FAILED';state['error_type']=type(exc).__name__;state['error']=str(exc);save()
        raise
    finally:session.close()


if __name__=='__main__':main()
