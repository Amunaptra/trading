"""14 fixed official CDN archives, checksum verification and whole-slot replay."""
from datetime import datetime,timezone
from decimal import Decimal
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import sys
import time
import urllib.request
import zipfile

ROOT=Path('/mnt/SlotEng/Project/trading');STAGE=Path('/tmp/lagged_session_source_20261017')
BASE='https://data.binance.vision/data/futures/um/monthly/'


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


def main():
    sys.path.insert(0,str(ROOT))
    import research_lab.alpha_program_v1 as alpha
    import tools
    alpha.__path__=[str(STAGE/'research_lab/alpha_program_v1'),*alpha.__path__]
    tools.__path__=[str(STAGE/'tools'),*tools.__path__]
    from tools.screen_lagged_session_prices_20261017 import evaluate
    manifest=STAGE/'official_manifest_v1.json';out=STAGE/'official_price_screen_v1.json'
    if manifest.exists() or out.exists():raise ValueError('immutable_initial_acquisition_inspect_process_before_resume')
    sha=lambda raw:hashlib.sha256(raw).hexdigest()
    cached_raw=(STAGE/'price_screen_v1.json').read_bytes();cached=json.loads(cached_raw)
    tasks=[]
    for symbol in ('BTCUSDT','ETHUSDT'):
        for kind,months in [('klines',('02','03','04')),('fundingRate',('02','03','04','05'))]:
            for month in months:
                date='2026-'+month
                relative=f'{kind}/{symbol}/1h/{symbol}-1h-{date}.zip' if kind=='klines' else f'{kind}/{symbol}/{symbol}-fundingRate-{date}.zip'
                tasks.append(dict(symbol=symbol,kind=kind,month=date,relative=relative))
    state=dict(state='RUNNING',requests=0,files=[],tasks=tasks,exchange_api_requests=0,financial_writes=0,runtime_changes=0,
               protocol_sha256=sha((STAGE/'docs/arch/strategy_acquisition_v1/LaggedSessionOfficialReconciliationV1.md').read_bytes()),
               implementation_sha256=sha(Path(__file__).read_bytes()),cached_screen_sha256=sha(cached_raw))
    def save():
        pending=manifest.with_suffix('.pending');pending.write_text(json.dumps(state,sort_keys=True,indent=2),encoding='utf-8');pending.replace(manifest)
    save()
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    def get(url,limit):
        if not url.startswith(BASE) or state['requests']>=28:raise ValueError('request_scope_budget')
        state['requests']+=1;save()
        with opener.open(url,timeout=15) as response:
            if response.status!=200:raise ValueError('HTTP_NOT_OK')
            body=response.read(limit+1)
            if len(body)>limit:raise ValueError('response_size_bound')
        return body
    hourly=[];funding=[];total=0
    try:
        for task in tasks:
            relative=task['relative'];url=BASE+relative;name=Path(relative).name
            checksum=get(url+'.CHECKSUM',4096).decode('utf-8').strip().split()
            if len(checksum)!=2 or checksum[1].lstrip('*')!=name or not re.fullmatch(r'[a-fA-F0-9]{64}',checksum[0]):raise ValueError('official_checksum_identity')
            expected=checksum[0].lower();target=STAGE/'official_archives'/relative
            existing=ROOT/'data_lake/raw/binance_um/monthly'/relative
            source=target if target.is_file() else existing if existing.is_file() else None
            if source and source.stat().st_size>1024**2:raise ValueError('existing_size_bound')
            body=source.read_bytes() if source else get(url,1024**2)
            if sha(body)!=expected:raise ValueError('checksum_mismatch')
            total+=len(body)
            if total>8*1024**2:raise ValueError('total_bytes_bound')
            with zipfile.ZipFile(io.BytesIO(body)) as archive:
                members=archive.infolist()
                if len(members)!=1 or members[0].filename!=name[:-4]+'.csv' or not 0<members[0].file_size<=4*1024**2:
                    raise ValueError('single_bounded_csv_member')
                data=list(csv.DictReader(io.TextIOWrapper(archive.open(members[0]),encoding='utf-8-sig')))
            seen=set()
            if not data:raise ValueError('nonempty_csv')
            for raw in data:
                if task['kind']=='klines':
                    start=int(raw['open_time']);end=int(raw['close_time'])
                    if start%3600000 or end!=start+3599999 or start in seen:raise ValueError('unique_hour_clock')
                    seen.add(start)
                    if datetime.fromtimestamp(start/1000,timezone.utc).strftime('%Y-%m')!=task['month']:raise ValueError('archive_month')
                    prices={key:Decimal(raw[key]) for key in ('open','high','low','close')}
                    if any(not p.is_finite() or p<=0 for p in prices.values()) or prices['low']>min(prices['open'],prices['close']) or prices['high']<max(prices['open'],prices['close']):raise ValueError('finite_positive_ohlc')
                    hourly.append(dict(symbol=task['symbol'],open_time=start,close_time=end,**{k:str(v) for k,v in prices.items()}))
                else:
                    stamp=int(raw['calc_time']);rate=Decimal(raw['last_funding_rate'])
                    if stamp in seen or not rate.is_finite() or Decimal(raw['funding_interval_hours'])<=0:raise ValueError('funding_identity')
                    seen.add(stamp)
                    if datetime.fromtimestamp(stamp/1000,timezone.utc).strftime('%Y-%m')!=task['month']:raise ValueError('funding_month')
                    funding.append(dict(symbol=task['symbol'],timestamp=stamp,funding_rate=str(rate)))
            if source is None:
                target.parent.mkdir(parents=True,exist_ok=True)
                with target.open('xb') as stream:stream.write(body)
                source=target
            state['files'].append(dict(**task,path=str(source),sha256=expected,bytes=len(body),rows=len(data),origin='EXISTING_VERIFIED' if source==existing else 'RESEARCH_CDN_ARCHIVE'))
            save();time.sleep(.05)
        result=evaluate(hourly,funding)
        old={(r['symbol'],r['entry_ms']):r for r in cached['rows']};comparisons=[]
        for row in result['rows']:
            prior=old[(row['symbol'],row['entry_ms'])]
            comparisons.append(dict(symbol=row['symbol'],entry_ms=row['entry_ms'],same_quality=prior['quality']==row['quality'],
                                    same_proposal_id=prior.get('proposal_id')==row.get('proposal_id'),
                                    same_side=prior.get('side')==row.get('side'),same_components=prior['scenarios']==row['scenarios']))
        result.update(authoritative_archives_verified=14,official_archive_inputs=True,exact_paper_replication=False,
                      cache_comparisons=comparisons,cached_screen_sha256=sha(cached_raw),
                      all_scheduled_slot_identities_unchanged=len(old)==len(result['rows'])==244,
                      hourly_rows=len(hourly),funding_rows=len(funding),settlement_mark_proxy_still_used=True)
        with out.open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
        state.update(state='COMPLETE',output_sha256=sha(out.read_bytes()),bytes=total);save()
        print(json.dumps(dict(state=state['state'],verified_files=len(state['files']),cdn_requests=state['requests'],bytes=total,
             quality_changes=sum(not r['same_quality'] for r in comparisons),side_changes=sum(not r['same_side'] for r in comparisons),
             exact_component_differences=sum(not r['same_components'] for r in comparisons),assets=result['assets'])))
    except Exception as error:
        state.update(state='FAILED',error_type=type(error).__name__,error=str(error)[:500]);save();raise


if __name__=='__main__':main()
