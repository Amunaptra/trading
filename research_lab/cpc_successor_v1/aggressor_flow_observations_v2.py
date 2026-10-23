"""Bounded ancillary observations in existing bar owner; no admission authority.

Three records/bar: first unknown, first complete, first complete disagreement.
Price receipt clocks, source IDs, bootstrap scheduling and financial rules stay
owned by the unchanged price contract. No IO or second cache/feed/poller.
"""
from copy import deepcopy
from decimal import Decimal
import base64
import gzip
import hashlib
import io
import json

from .aggressor_flow_v1 import FIELDS, normalize_flow
from .five_minute_source_v2 import visible_public_bars

KEY = 'aggressor_flow_observations_v2'
SCHEMA = 'CPCSuccessorAggressorFlowV1-research'
KNOWN = ('OK', 'NO_RECORDED_TRADES')


def attach_flow(row, raw):
    fields = {name: raw.get(name) for name in FIELDS}
    if any(value is not None and (type(value) not in (str,int) or len(str(value))>64)
           for value in fields.values()):
        fields = {name: 'invalid' for name in FIELDS}
    return dict(row, aggressor_flow=dict(normalize_flow(fields), schema_version=SCHEMA,
        raw_fields=fields, observed_at_ms=row['received_at_ms'],source_ref=row['source_ref'],
        runtime_authority='NONE',execution_authority='NONE'))


def _validate(flow, *, close_time):
    if type(close_time) is not int:
        raise ValueError('flow_bar_close_clock')
    if not isinstance(flow,dict) or flow.get('schema_version')!=SCHEMA:
        raise ValueError('flow_observation_schema')
    at=flow.get('observed_at_ms');ref=flow.get('source_ref')
    if type(at) is not int or not close_time<at<10**16:
        raise ValueError('flow_observation_clock')
    if not isinstance(ref,str) or not 1<=len(ref)<=256:
        raise ValueError('flow_observation_reference')
    if any(flow.get(k)!='NONE' for k in ('runtime_authority','execution_authority')):
        raise ValueError('flow_observation_authority')
    fields=flow.get('raw_fields')
    if not isinstance(fields,dict) or set(fields)!=set(FIELDS):
        raise ValueError('flow_observation_fields')
    if any(v is not None and (type(v) not in (str,int) or len(str(v))>64) for v in fields.values()):
        raise ValueError('flow_observation_scalar_bound')
    measured=normalize_flow(fields)
    if any(flow.get(k)!=v for k,v in measured.items()):
        raise ValueError('flow_observation_measurement')
    return dict(measured,schema_version=SCHEMA,raw_fields=deepcopy(fields),observed_at_ms=at,
                source_ref=ref,runtime_authority='NONE',execution_authority='NONE')


def _identity(flow):
    return tuple(Decimal(str(flow['values'][name])) for name in FIELDS)


def _compact(observations):
    ordered=sorted(observations,key=lambda f:(f['observed_at_ms'],f['source_ref']))
    unknown=next((f for f in ordered if f['quality'] not in KNOWN),None)
    known=[f for f in ordered if f['quality'] in KNOWN]
    first=known[0] if known else None
    conflict=next((f for f in known[1:] if _identity(f)!=_identity(first)),None) if first else None
    return sorted([f for f in (unknown,first,conflict) if f is not None],
                  key=lambda f:(f['observed_at_ms'],f['source_ref']))


def retain_observations(row):
    observations=row.get(KEY,[])
    if not isinstance(observations,list) or len(observations)>3:
        raise ValueError('flow_observation_count_bound')
    clean=[_validate(f,close_time=row['close_time']) for f in observations]
    if 'aggressor_flow' in row:
        flow=_validate(row['aggressor_flow'],close_time=row['close_time'])
        if flow['observed_at_ms']!=row['received_at_ms'] or flow['source_ref']!=row['source_ref']:
            raise ValueError('flow_direct_receipt_binding')
        clean.append(flow)
    return _compact(clean)


def merge_observations(first, second, result):
    """Only ancillary metadata; callers already checked identical price bars."""
    a,b=first.get(KEY,[]),second.get(KEY,[])
    if a or b:
        result=dict(result)
        result[KEY]=_compact(a+b)
    return result


def work_flow_evidence(work, *, as_of_ms, max_close_delay_ms):
    receipts=work['receipts'];symbol=work['symbol']
    source=visible_public_bars(receipts,symbol=symbol,as_of_ms=as_of_ms,
                               max_close_delay_ms=max_close_delay_ms)
    if source['source_evidence_id']!=work['source']['source_evidence_id']:
        raise ValueError('flow_work_price_evidence_changed')
    bars=[]
    for bar in source['bars']:
        matches=[r for r in receipts if r['close_time']==bar['close_time'] and r['received_at_ms']<=as_of_ms]
        observed=_compact([f for r in matches for f in retain_observations(r)
                           if f['observed_at_ms']<=as_of_ms])
        known=[f for f in observed if f['quality'] in KNOWN]
        if len(known)>1:
            item=dict(quality='CONFLICT',values=None,reason='complete_observations_disagree',
                      observed_at_ms=known[1]['observed_at_ms'],source_ref=None)
        elif known:
            item={k:known[0][k] for k in ('quality','values','reason','observed_at_ms','source_ref')}
        elif observed:
            item={k:observed[0][k] for k in ('quality','values','reason','observed_at_ms','source_ref')}
        else:
            item=dict(quality='MISSING',values=None,reason='no_retained_flow',observed_at_ms=None,source_ref=None)
        bars.append(dict(close_time=bar['close_time'],**item,observations=observed))
    result=dict(schema_version='CPCSuccessorWorkFlowEvidenceV2-research',symbol=symbol,
        as_of_ms=as_of_ms,price_evidence_id=source['source_evidence_id'],bars=bars,
        runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False,
        economic_validation=False,request_count=0)
    result['evidence_id']=hashlib.sha256(json.dumps(result,sort_keys=True,allow_nan=False).encode()).hexdigest()
    return result


def archive_flow_evidence(evidence):
    """Bounded ancillary cold archive; no hot UI or price evidence growth."""
    raw=json.dumps(evidence,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    if len(raw)>262144:
        raise ValueError('flow_archive_raw_bound')
    buffer=io.BytesIO()
    with gzip.GzipFile(fileobj=buffer,mode='wb',mtime=0,filename='',compresslevel=6) as out:
        out.write(raw)
    encoded=base64.b64encode(buffer.getvalue()).decode('ascii')
    if len(encoded)>32768:
        raise ValueError('flow_archive_encoded_bound')
    counts={quality:sum(bar['quality']==quality for bar in evidence['bars'])
            for quality in ('OK','MISSING','INVALID','NO_RECORDED_TRADES','CONFLICT')}
    return dict(schema_version='CPCSuccessorWorkFlowArchiveV2-research',
        raw_sha256=hashlib.sha256(raw).hexdigest(),raw_bytes=len(raw),gzip_base64=encoded,
        evidence_id=evidence['evidence_id'],price_evidence_id=evidence['price_evidence_id'],
        quality_counts=counts,runtime_authority='NONE',execution_authority='NONE')


def archive_work_observations(work, *, as_of_ms, max_close_delay_ms):
    """Hot owner retains inputs only; expensive measurement belongs to cold replay.

    Work was already validated/evaluated by the price owner. Copy/filter the
    bounded ancillary observations, don't repeatedly parse Decimals on the hot
    path. Existing price/source evidence is frozen alongside the flow inputs.
    """
    if type(as_of_ms) is not int or as_of_ms<work['source']['as_of_ms']:
        raise ValueError('flow_archive_work_clock')
    receipts=[]
    for row in work['receipts']:
        if row['received_at_ms']>as_of_ms:
            raise ValueError('flow_archive_future_price')
        value=dict(row)
        if KEY in value:
            value[KEY]=[f for f in value[KEY] if f['observed_at_ms']<=as_of_ms]
        receipts.append(value)
    body=dict(schema_version='CPCSuccessorWorkFlowInputsV2-research',as_of_ms=as_of_ms,
        max_close_delay_ms=max_close_delay_ms,work=dict(symbol=work['symbol'],
        receipts=receipts,source=work['source']),runtime_authority='NONE',execution_authority='NONE')
    raw=json.dumps(body,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    if len(raw)>262144:raise ValueError('flow_archive_raw_bound')
    buffer=io.BytesIO()
    with gzip.GzipFile(fileobj=buffer,mode='wb',mtime=0,filename='',compresslevel=6) as out:out.write(raw)
    encoded=base64.b64encode(buffer.getvalue()).decode('ascii')
    if len(encoded)>32768:raise ValueError('flow_archive_encoded_bound')
    return dict(schema_version='CPCSuccessorWorkFlowInputsArchiveV2-research',
        raw_sha256=hashlib.sha256(raw).hexdigest(),raw_bytes=len(raw),gzip_base64=encoded,
        price_evidence_id=work['source']['source_evidence_id'],runtime_authority='NONE',execution_authority='NONE')


def replay_work_archive(archive):
    if archive.get('schema_version')!='CPCSuccessorWorkFlowInputsArchiveV2-research':
        raise ValueError('flow_archive_schema')
    encoded=archive.get('gzip_base64')
    if not isinstance(encoded,str) or len(encoded)>32768:raise ValueError('flow_archive_encoded_bound')
    with gzip.GzipFile(fileobj=io.BytesIO(base64.b64decode(encoded,validate=True))) as stream:
        raw=stream.read(262145)
    if len(raw)>262144 or len(raw)!=archive.get('raw_bytes') or hashlib.sha256(raw).hexdigest()!=archive.get('raw_sha256'):
        raise ValueError('flow_archive_content_identity')
    body=json.loads(raw)
    if (body.get('schema_version')!='CPCSuccessorWorkFlowInputsV2-research'
            or any(body.get(k)!='NONE' or archive.get(k)!='NONE' for k in ('runtime_authority','execution_authority'))):
        raise ValueError('flow_archive_authority')
    result=work_flow_evidence(body['work'],as_of_ms=body['as_of_ms'],max_close_delay_ms=body['max_close_delay_ms'])
    if result['price_evidence_id']!=archive['price_evidence_id']:raise ValueError('flow_archive_price_identity')
    return result
