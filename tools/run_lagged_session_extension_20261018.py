"""Fixed May time-slice: eight official archives, two checksum GETs maximum."""
from datetime import datetime,timezone
from decimal import Decimal as D,localcontext
import csv
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import sys
import unittest
import urllib.request
import zipfile

ROOT=Path('/mnt/SlotEng/Project/trading')
STAGE=Path('/tmp/lagged_session_extension_20261018')
OLD=ROOT/'data_lake/research/lagged_session_source_20261017_v1'
BASE='https://data.binance.vision/data/futures/um/monthly/'
LOWER=1777593600000;UPPER=1779235200000;HOUR=3600000


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


def independent_cash(rows,hourly,funding):
    """Do not reuse evaluator direction or payment/fee calculation."""
    with localcontext() as context:
        context.prec=50
        index={(b['symbol'],b['open_time']):b for b in hourly}
        checked=0
        for row in rows:
            if row.get('scenarios') is None:continue
            s=row['symbol'];start=row['entry_ms'];end=row['exit_ms']
            hour=datetime.fromtimestamp(start/1000,timezone.utc).hour
            if s=='ETHUSDT' and hour==17:side='long'
            else:
                a=D(index[(s,start-25*HOUR)]['close']);b=D(index[(s,start-13*HOUR)]['close'])
                side='short' if b>a else 'long' if b<a else 'flat'
            if row['side']!=side:raise ValueError('independent_side_mismatch')
            if side=='flat':
                if any(D(v)!=0 for vals in row['scenarios'].values() for v in vals.values()):raise ValueError('flat_cash')
                checked+=1;continue
            entry=D(index[(s,start)]['open']);exit=D(index[(s,end)]['open']);sign=1 if side=='long' else -1
            price=sign*(exit-entry)/entry;lo=hi=D(0)
            for f in funding:
                if f['symbol']!=s or not start<=f['timestamp']<=end:continue
                markproxy=D(index[(s,f['timestamp']//HOUR*HOUR)]['open'])
                payment=-sign*D(f['funding_rate'])*markproxy/entry
                boundary=f['timestamp'] in (start,end)
                lo+=min(D(0),payment) if boundary else payment
                hi+=max(D(0),payment) if boundary else payment
            for cost in (5,10,20):
                fee=D(cost)/10000*(1+exit/entry)
                expected=dict(price=price,funding_lower=lo,funding_upper=hi,friction=fee,net_lower=price+lo-fee,net_upper=price+hi-fee)
                for key,value in expected.items():
                    if abs(D(row['scenarios'][str(cost)][key])-value)>D('1e-22'):
                        raise ValueError('independent_cash_mismatch')
            checked+=1
        return checked


def main():
    if (STAGE/'manifest_v1.json').exists():raise ValueError('immutable_run_inspect_existing_process')
    sys.path.insert(0,str(ROOT))
    import tools
    import research_lab.alpha_program_v1 as alpha
    import research_lab.alpha_program_v1.tests as tests
    tools.__path__=[str(STAGE/'tools'),*tools.__path__]
    alpha.__path__=[str(STAGE/'research_lab/alpha_program_v1'),*alpha.__path__]
    tests.__path__=[str(STAGE/'research_lab/alpha_program_v1/tests'),*tests.__path__]
    from tools.screen_lagged_session_prices_20261017 import evaluate
    from tools.lagged_session_path_diagnostic_20261018 import paths,summarize
    spec=importlib.util.spec_from_file_location('guard','/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py')
    guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard);guard.guards()
    policy=ROOT/'execution_layer_v4/config/successor_evaluation_v2.json'
    policy_before=digest(policy)
    if policy_before!='59fcad046b9c532b18f7c7243acf45e96b0f8b87ae2bcc090e1389f5c987778d':raise ValueError('policy_drift')
    suite=unittest.defaultTestLoader.loadTestsFromNames(['research_lab.alpha_program_v1.tests.test_lagged_session_proposal_v1','tools.test_lagged_session_price_screen_20261017','tools.test_lagged_session_extension_20261018'])
    testresult=unittest.TextTestRunner(verbosity=1).run(suite)
    if not testresult.wasSuccessful() or testresult.testsRun!=24 or testresult.skipped:raise ValueError('24tests_required')
    prior=OLD/'official_manifest_v1.json'
    if digest(prior)!='94ecef16c2ae64ea2d5a5ea9597dce94e1047e2f286ef4541407a31f63e8c214':raise ValueError('prior_manifest_pin')
    reused={r['relative']:r for r in json.loads(prior.read_text())['files']}
    state=dict(state='RUNNING',requests=0,files=[],tests_passed=24,financial_writes=0,runtime_changes=0,exchange_requests=0,
               protocol_sha256=digest(STAGE/'protocol.md'),implementation_sha256=digest(Path(__file__)),
               prior_manifest_sha256=digest(prior),started_at=datetime.now(timezone.utc).isoformat())
    manifest=STAGE/'manifest_v1.json'
    def save():
        temp=manifest.with_suffix('.pending');temp.write_text(json.dumps(state,sort_keys=True,indent=2));temp.replace(manifest)
    save()
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    hourly=[];funding=[];compressed=uncompressed=0
    try:
        for symbol in ('BTCUSDT','ETHUSDT'):
            for kind in ('klines','fundingRate'):
                for month in ('04','05'):
                    date='2026-'+month
                    rel=f'{kind}/{symbol}/1h/{symbol}-1h-{date}.zip' if kind=='klines' else f'{kind}/{symbol}/{symbol}-fundingRate-{date}.zip'
                    path=ROOT/'data_lake/raw/binance_um/monthly'/rel
                    if not path.is_file() or path.stat().st_size>1024**2:raise ValueError('existing_archive_required')
                    raw=path.read_bytes();sha=hashlib.sha256(raw).hexdigest();compressed+=len(raw)
                    if rel in reused:
                        if sha!=reused[rel]['sha256']:raise ValueError('reused_archive_changed')
                        provenance='PRIOR_SEALED_OFFICIAL_CHECKSUM'
                    else:
                        if state['requests']>=2:raise ValueError('2request_budget')
                        state['requests']+=1;save()
                        with opener.open(BASE+rel+'.CHECKSUM',timeout=15) as response:
                            if response.status!=200:raise ValueError('checksum_http')
                            checksum=response.read(4097)
                        if len(checksum)>4096:raise ValueError('checksum_size')
                        parts=checksum.decode().split()
                        if len(parts)!=2 or not re.fullmatch('[0-9a-fA-F]{64}',parts[0]) or parts[1].lstrip('*')!=path.name or parts[0].lower()!=sha:
                            raise ValueError('official_checksum_mismatch')
                        provenance='NEW_OFFICIAL_CHECKSUM'
                    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                        members=archive.infolist()
                        if len(members)!=1 or members[0].filename!=path.stem+'.csv' or not 0<members[0].file_size<=4*1024**2:
                            raise ValueError('safe_single_csv')
                        uncompressed+=members[0].file_size
                        if compressed>8*1024**2 or uncompressed>16*1024**2:raise ValueError('total_input_budget')
                        records=list(csv.DictReader(io.TextIOWrapper(archive.open(members[0]),encoding='utf-8-sig')))
                    seen=set()
                    for row in records:
                        stamp=int(row['open_time'] if kind=='klines' else row['calc_time'])
                        if stamp in seen or datetime.fromtimestamp(stamp/1000,timezone.utc).strftime('%Y-%m')!=date:raise ValueError('unique_month_clock')
                        seen.add(stamp)
                        if kind=='klines':
                            if stamp%HOUR or int(row['close_time'])!=stamp+HOUR-1:raise ValueError('hour_clock')
                            values={k:D(row[k]) for k in ('open','high','low','close')}
                            if any(not v.is_finite() or v<=0 for v in values.values()) or values['low']>min(values['open'],values['close']) or values['high']<max(values['open'],values['close']):raise ValueError('ohlc')
                            hourly.append(dict(symbol=symbol,open_time=stamp,close_time=int(row['close_time']),**{k:str(v) for k,v in values.items()}))
                        else:
                            rate=D(row['last_funding_rate']);interval=D(row['funding_interval_hours'])
                            if not rate.is_finite() or not interval.is_finite() or interval<=0:raise ValueError('funding')
                            funding.append(dict(symbol=symbol,timestamp=stamp,funding_rate=str(rate)))
                    state['files'].append(dict(path=str(path),sha256=sha,bytes=len(raw),rows=len(records),checksum_provenance=provenance));save()
        result=evaluate(hourly,funding,lower=LOWER,upper=UPPER)
        if len(result['rows'])!=76:raise ValueError('all76required')
        verified=independent_cash(result['rows'],hourly,funding)
        path_rows=paths(result['rows'],hourly)
        for row in path_rows:
            if row['path_quality']=='UNKNOWN':raise ValueError('unknown_path')
        for file in state['files']:
            if digest(Path(file['path']))!=file['sha256']:raise ValueError('input_changed')
        guard.guards()
        if digest(policy)!=policy_before:raise ValueError('evaluation_policy_changed')
        result.update(schema_version='LaggedSessionTemporalExtensionDiagnosticV1',window_lower_ms=LOWER,window_upper_ms=UPPER,
                      conditional_old_cache_not_exact_paper_replay=False,not_exact_paper_replay=True,
                      authoritative_official_archives=True,independent_untouched_holdout=False,
                      independent_cash_components_verified=verified,path_rows=path_rows,path_summary=summarize(path_rows),
                      path_basis='PUBLIC_TRADE_HOURLY_OHLC_NOT_MARK_NOT_STOP_REPLAY',financial_pins_unchanged=True,
                      policy_sha256=policy_before,tests_passed=24,protocol_sha256=state['protocol_sha256'])
        out=STAGE/'extension_v1.json'
        with out.open('x') as stream:json.dump(result,stream,sort_keys=True,indent=2)
        state.update(state='COMPLETE',output_sha256=digest(out),compressed_bytes=compressed,uncompressed_bytes=uncompressed,
                     observed_intervals=verified,financial_pins_unchanged=True,finished_at=datetime.now(timezone.utc).isoformat());save()
        print(json.dumps(dict(manifest=state,assets=result['assets'],path_summary=result['path_summary'])))
    except Exception as error:
        state.update(state='FAILED',error_type=type(error).__name__,error=str(error)[:500]);save();raise


if __name__=='__main__':main()
