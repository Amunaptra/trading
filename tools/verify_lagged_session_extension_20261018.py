"""Independent raw-ZIP path recomputation and sealed experiment proof, no network."""
from decimal import Decimal as D,localcontext
import csv
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import zipfile

STAGE=Path('/tmp/lagged_session_extension_20261018')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    output=STAGE/'verification_v1.json'
    if output.exists():raise ValueError('immutable_proof')
    manifest=json.loads((STAGE/'manifest_v1.json').read_text())
    result=json.loads((STAGE/'extension_v1.json').read_text())
    if manifest['state']!='COMPLETE' or manifest['output_sha256']!=sha(STAGE/'extension_v1.json'):raise ValueError('complete_seal_required')
    if len(result['rows'])!=76 or result['independent_cash_components_verified']!=74 or manifest['tests_passed']!=24:raise ValueError('complete_population')
    if manifest['protocol_sha256']!=sha(STAGE/'protocol.md'):raise ValueError('protocol_pin')
    raw={}
    for item in manifest['files']:
        path=Path(item['path'])
        if sha(path)!=item['sha256']:raise ValueError('archive_changed')
        if '/klines/' not in str(path):continue
        symbol=path.name.split('-')[0]
        with zipfile.ZipFile(path) as archive:
            for row in csv.DictReader(io.TextIOWrapper(archive.open(archive.namelist()[0]),encoding='utf-8-sig')):
                key=(symbol,int(row['open_time']))
                if key in raw:raise ValueError('duplicate_raw_key')
                raw[key]=row
    path_index={(r['symbol'],r['entry_ms']):r for r in result['path_rows']}
    checked=outside=0
    with localcontext() as context:
        context.prec=50
        for row in result['rows']:
            p=path_index[(row['symbol'],row['entry_ms'])]
            if row['quality']=='OUTSIDE_DEVELOPMENT_WINDOW':
                if p['path_quality']!='NOT_OBSERVED':raise ValueError('outside_path')
                outside+=1;continue
            if p['path_quality']!='TRADE_OHLC_DIAGNOSTIC':raise ValueError('all_observed_nonflat_required')
            bars=[raw[(row['symbol'],row['entry_ms']+i*3600000)] for i in range(12)]
            entry=D(bars[0]['open'])
            high=max(D(b['high']) for b in bars);low=min(D(b['low']) for b in bars)
            if row['side']=='long':mfe=max(D(0),(high-entry)/entry);mae=max(D(0),(entry-low)/entry)
            elif row['side']=='short':mfe=max(D(0),(entry-low)/entry);mae=max(D(0),(high-entry)/entry)
            else:raise ValueError('unexpected_flat')
            if abs(D(p['mfe'])-mfe)>D('1e-22') or abs(D(p['mae'])-mae)>D('1e-22'):
                raise ValueError('independent_excursion_mismatch')
            checked+=1
    if checked!=74 or outside!=2 or len(path_index)!=76:raise ValueError('all_path_population')
    spec=importlib.util.spec_from_file_location('guard','/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py')
    guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard);guard.guards()
    policy=guard.ROOT/'execution_layer_v4/config/successor_evaluation_v2.json'
    if sha(policy)!=result['policy_sha256']:raise ValueError('policy_changed')
    proof=dict(tests_passed=24,scheduled_slots=76,observed_slots=74,outside_slots_retained=2,
               independent_raw_path_recomputations=checked,independent_cash_components_verified=74,
               raw_files_rehashed=len(manifest['files']),cdn_requests_during_acquisition=2,
               verification_requests=0,financial_pins_unchanged=True,financial_writes=0,runtime_changes=0,
               execution_authority='NONE',economic_source_qualified=False,
               manifest_sha256=sha(STAGE/'manifest_v1.json'),extension_sha256=sha(STAGE/'extension_v1.json'))
    with output.open('x') as stream:json.dump(proof,stream,sort_keys=True,indent=2)
    print(json.dumps(proof))


if __name__=='__main__':main()
