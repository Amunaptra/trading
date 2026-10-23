"""Independent Decimal50/raw-pointer verification, NAS cold pack only."""
import base64
from decimal import Decimal as D,localcontext
import gzip
import hashlib
import json
from pathlib import Path

PACK=Path('/tmp/successor_recent_public_paths_20261018')


def original_bytes(record):
    pointer=record['pointer']
    if pointer['bytes']>1024*1024:raise ValueError('pointer_bound')
    with Path(pointer['path']).open('rb') as stream:
        stream.seek(pointer['offset']);raw=stream.read(pointer['bytes'])
    envelope=json.loads(raw)
    event=record['event']
    canonical=json.dumps(event,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
    if hashlib.sha256(canonical).hexdigest()!=pointer['record_sha256']:
        raise ValueError('pointer_event_checksum')
    claimed=envelope.pop('record_sha256',None)
    if claimed!=pointer['record_sha256'] or event!=envelope:
        # The durable line is the event plus its checksum field. Require its
        # exact body and embedded hash, not just the copied evidence object's hash.
        raise ValueError('pointer_raw_event_mismatch')
    archive=event['aggressor_flow_evidence'];body=gzip.decompress(base64.b64decode(archive['gzip_base64'],validate=True))
    if hashlib.sha256(body).hexdigest()!=archive['raw_sha256']:raise ValueError('receipt_hash')
    return json.loads(body)['work']['source']['bars']


def main():
    manifest=json.loads((PACK/'manifest.json').read_bytes())
    analyzed=json.loads((PACK/'analysis_v1.json').read_bytes())
    outputs={r['candidate']:r for group in analyzed['groups'] for r in group['rows']}
    pointers=0;count=0;closes=0;unknown=0
    with localcontext() as ctx:
        ctx.prec=50
        for group in manifest['groups']:
            directory=PACK/group['name'];raw=(directory/'capture.json').read_bytes()
            if hashlib.sha256(raw).hexdigest()!=group['capture_sha256']:raise ValueError('capture_pin')
            capture=json.loads(raw)
            sources={r['candidate']:r for r in json.loads((directory/'sources.json').read_bytes())['owners']}
            paths={r['candidate']:r for r in json.loads((directory/'public_paths_v1.json').read_bytes())['owners']}
            for row in capture['owners']:
                cid=row['candidate'];owner=row['owner'];plan=owner['signal_plan'];out=outputs[cid]
                original_bytes(sources[cid]['source']);pointers+=1;count+=1
                start=owner['entry_order']['time'];end=max(o['time'] for o in owner['exit_orders'])
                expected=[]
                tick=(start//300000+1)*300000-1
                if tick<=start:tick+=300000
                while tick<=end:expected.append(tick);tick+=300000
                if not expected:
                    unknown+=1
                    if paths[cid]['source'] is not None or out['public_base_reentry_at_closed_close'] is not None:
                        raise ValueError('unknown_not_null')
                    continue
                bars=original_bytes(paths[cid]['source']);pointers+=1
                selected=[b for b in bars if start<b['close_time']<=end]
                if [b['close_time'] for b in selected]!=expected:raise ValueError('closed_clock_coverage')
                if len(selected)!=len(out['public_close_observations']):raise ValueError('observation_count')
                sign=D(1 if plan['side']=='long' else -1);level=D(plan['frozen_breakout_level'])
                stop=D(plan['stop_price']);target=D(plan['target_price'])
                for bar,observed in zip(selected,out['public_close_observations']):
                    price=D(str(bar['close']));closes+=1
                    flags=dict(back_inside_frozen_base=sign*(price-level)<=0,
                               close_beyond_original_stop=sign*(price-stop)<=0,
                               close_beyond_original_target=sign*(price-target)>=0)
                    if any(observed[k] is not v for k,v in flags.items()):raise ValueError('independent_flag_mismatch')
                    if D(observed['public_close'])!=price:raise ValueError('independent_price_mismatch')
    proof=dict(owners=count,original_byte_pointers_verified=pointers,closed_price_observations=closes,
               unknown_resolution=unknown,decimal_precision=50,exchange_requests=0,runtime_changes=0,
               financial_writes=0,economic_cure_established=False)
    with (PACK/'independent_verification_v1.json').open('x') as stream:json.dump(proof,stream,indent=2,sort_keys=True)
    print(json.dumps(proof))


if __name__=='__main__':main()
