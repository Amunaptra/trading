"""Evidence-only existing Demo events. No transport/order/decision authority.

The hot path only offers bounded scalar data to a nonblocking queue. One worker
reads existing local ownership/Mark projections and writes segmented journals.
Full disk/quota/queue means declared missing evidence, NEVER a trading failure.
"""
from collections import Counter
from datetime import datetime, timezone
import json
import logging
import math
import os
from pathlib import Path
import queue
import shutil
import sqlite3
import threading
import time
import uuid

LOG=logging.getLogger(__name__)
KEYS=('e','s','E','T','u','b','a','B','A','st')


class PriceEvidence:
    def __init__(self, root, config):
        self.root=Path(root)
        self.config=dict(config)
        # Resource settings are recording-only, never entry/management policy.
        for key,low,high in [('queue_records',64,8192),('segment_bytes',65536,16*1024**2),
                             ('total_bytes',1024**2,256*1024**3),('max_owners',10,256),
                             ('post_close_ms',60000,86400000)]:
            if type(config.get(key)) is not int or not low<=config[key]<=high:
                raise ValueError('invalid_evidence_resource_'+key)
        self.destination=self.root/'data_lake/research/demo_price_evidence_v1'
        self.run_id=uuid.uuid4().hex
        self.queue=queue.Queue(maxsize=config['queue_records'])
        self.watches={}
        self.watch_generation=0
        self.counters=Counter()
        self.error=None
        self.last_write_ms=None
        self.thread=None
        self.stop_event=threading.Event()
        self.handle=None
        self.segment_size=0
        self.total_size=0
        self.segment_number=0
        self.sequence=0
        self.mark_heads={}
        self.last_owner_refresh_ms=None
        self.owner_manifest=None
        self.writer_lock=None
        self.last_error=None
        self.last_recovered_at_ms=None
        self.active_gap=None
        self.recent_gaps=[]
        self.gap_count=0
        self.previous_run_id=None

    def offer(self, event, received_ms, stream_id):
        """Never call disk, SQLite, network, or a blocking queue operation."""
        if not isinstance(event,dict):
            return
        owners=self.watches.get(event.get('s'))
        if not owners:return
        payload={k:event[k] for k in KEYS if k in event}
        if any(not isinstance(v,(str,int,float,bool,type(None))) or len(str(v))>128
               or (isinstance(v,float) and not math.isfinite(v))
               for v in payload.values()):
            self.counters['malformed_offers']+=1
            return
        item=dict(kind='received_demo_book',environment='binance_futures_demo',
                  received_at_ms=received_ms,received_monotonic_ns=time.monotonic_ns(),
                  stream_id=stream_id,event=payload,owner_candidates=owners,
                  watch_generation=self.watch_generation,
                  decision_acceptance='NOT_ATTESTED_RAW_OBSERVATION')
        try:
            self.queue.put_nowait(item)
            self.counters['offered']+=1
        except queue.Full:
            self.counters['queue_dropped']+=1

    def status(self):
        return dict(schema='DemoPriceEvidenceStatusV1',enabled=True,run_id=self.run_id,
                    generated_at_ms=int(time.time()*1000),process_id=os.getpid(),
                    writer_alive=bool(self.thread and self.thread.is_alive()),
                    watched_symbols=len(self.watches),watch_generation=self.watch_generation,
                    queue_depth=self.queue.qsize(),counters=dict(self.counters),
                    error=self.error,last_write_ms=self.last_write_ms,
                    last_error=self.last_error,last_recovered_at_ms=self.last_recovered_at_ms,
                    active_gap=self.active_gap,recent_gaps=list(self.recent_gaps),
                    gap_count=self.gap_count,previous_run_id=self.previous_run_id,
                    recording_total_bytes=self.total_size,
                    recording_quota_bytes=self.config['total_bytes'],
                    recording_quota_fraction=self.total_size/self.config['total_bytes'],
                    owner_refresh_at_ms=self.last_owner_refresh_ms,
                    complete_tick_coverage=False,trigger_mark_ticks=False,
                    exchange_requests=0,decision_authority='NONE')

    def record_error(self, exc, now_ms):
        """Keep diagnostics after recovery; never called by the quote hot path."""
        self.error=type(exc).__name__+':'+str(exc)[:180]
        self.last_error=dict(detail=self.error,observed_at_ms=now_ms,run_id=self.run_id)
        self.counters['writer_errors']+=1
        if self.active_gap is None:
            self.gap_count+=1
            self.active_gap=dict(observed_at_ms=now_ms,
                coverage_unknown_since_ms=self.last_write_ms or now_ms,
                reason=self.error,run_id=self.run_id,lost_record_count=None)
        self.active_gap['last_error']=self.error
        self.active_gap['last_error_observed_at_ms']=now_ms

    def recover_error(self, now_ms):
        if self.active_gap is not None:
            if self.last_write_ms is None or self.last_write_ms<self.active_gap['observed_at_ms']:
                return  # A maintenance retry alone does not prove storage recovery.
            gap=dict(self.active_gap,recovered_at_ms=now_ms)
            self.recent_gaps=(self.recent_gaps+[gap])[-32:]
            self.last_recovered_at_ms=now_ms
            self.active_gap=None
        self.error=None

    def load_health_history(self):
        """One bounded snapshot survives reload; import legacy status once."""
        path=self.destination/'health_history_v1.json'
        if path.exists():
            if path.stat().st_size>65536:raise ValueError('evidence_health_bound')
            prior=json.loads(path.read_bytes())
            if prior.get('schema')!='DemoPriceEvidenceHealthV1':
                raise ValueError('evidence_health_schema')
            self.last_error=prior.get('last_error')
            self.last_recovered_at_ms=prior.get('last_recovered_at_ms')
            self.recent_gaps=prior.get('recent_gaps',[])
            if not isinstance(self.recent_gaps,list) or len(self.recent_gaps)>32:
                raise ValueError('evidence_health_gap_bound')
            self.gap_count=int(prior.get('gap_count',0))
            self.active_gap=prior.get('active_gap')
        else:
            statuses=list(self.destination.glob('status-*.json'))
            if len(statuses)>4096:raise ValueError('evidence_status_file_bound')
            prior={}
            for candidate in statuses:
                if candidate.stat().st_size>65536:raise ValueError('evidence_status_bound')
                row=json.loads(candidate.read_bytes())
                if row.get('generated_at_ms',0)>prior.get('generated_at_ms',0):prior=row
            if prior.get('error'):
                self.last_error=dict(detail=prior['error'],observed_at_ms=prior['generated_at_ms'],
                    run_id=prior.get('run_id'),imported_legacy_status=True)
        if prior:
            self.previous_run_id=prior.get('run_id')
            if self.active_gap is None:
                self.gap_count+=1
                self.active_gap=dict(observed_at_ms=int(time.time()*1000),
                    coverage_unknown_since_ms=prior.get('last_write_ms') or prior.get('generated_at_ms'),
                    reason=prior.get('error') or 'writer_epoch_transition',
                    run_id=prior.get('run_id'),lost_record_count=None)

    def refresh_owners(self, now_ms):
        ledger=self.root/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3'
        if not ledger.exists():
            raise ValueError('ownership_ledger_missing')
        db=sqlite3.connect(ledger.as_uri()+'?mode=ro',uri=True,timeout=.2)
        try:
            db.execute('PRAGMA query_only=ON')
            budget=[0]
            def progress():
                budget[0]+=1
                return int(budget[0]>2000)
            db.set_progress_handler(progress,1000)
            # Active old owners cannot be lost merely because their entry is old.
            rows=db.execute("SELECT candidate,state,payload FROM reservations WHERE "
                "state IN ('FILLED','SUBMITTING','OUTCOME_UNKNOWN') OR "
                "(state='CLOSED' AND expires>=?) LIMIT 1001",
                (now_ms-self.config['post_close_ms']-3600000,)).fetchall()
            previous=[r['candidate'] for r in self.owner_manifest or []]
            if previous:
                extra=db.execute('SELECT candidate,state,payload FROM reservations WHERE candidate IN ('
                    +','.join('?' for _ in previous)+')',previous).fetchall()
                rows=list({row[0]:row for row in rows+extra}.values())
        finally:db.close()
        if len(rows)>1000:
            raise ValueError('ownership_query_bound')
        selected=[]
        for candidate,state,payload in rows:
            if len(payload)>262144:
                raise ValueError('owner_payload_bound')
            owner=json.loads(payload)
            entry=owner.get('entry_order') or {}
            if not entry.get('orderId') or not entry.get('time'):
                continue
            symbol=owner.get('symbol')
            if not isinstance(symbol,str) or not symbol.isalnum() or len(symbol)>32:
                raise ValueError('owner_symbol_invalid')
            exits=owner.get('exit_orders') or ([owner['exit_order']] if owner.get('exit_order') else [])
            end=max((int(o.get('time',0)) for o in exits),default=None)
            if state=='CLOSED' and (end is None or now_ms>end+self.config['post_close_ms']):
                continue
            selected.append(dict(candidate=candidate,symbol=symbol,state=state,
                                 entry_ms=int(entry['time']),exit_ms=end,
                                 entry_order_id=entry['orderId']))
        selected.sort(key=lambda r:(r['state']=='CLOSED',-r['entry_ms'],r['candidate']))
        omitted=max(0,len(selected)-self.config['max_owners'])
        self.counters['owners_omitted_current']=omitted
        selected=selected[:self.config['max_owners']]
        watches={}
        for row in selected:watches.setdefault(row['symbol'],[]).append(row['candidate'])
        watches={k:tuple(v) for k,v in watches.items()}
        if selected!=self.owner_manifest:
            generation=self.watch_generation+1
            self.write_record(dict(kind='owner_manifest',generation=generation,
                                   observed_at_ms=now_ms,owners=selected,omitted=omitted))
            self.watch_generation=generation
            self.owner_manifest=selected
        self.watches=watches
        self.last_owner_refresh_ms=now_ms

    def capture_existing_marks(self, now_ms):
        # Snapshot sampling only. Source timestamps are not exchange event clocks.
        for relative in ['execution_layer_v4/runtime/positions_state.json',
                         'execution_layer_v4/runtime/profit_lock_mirror.json']:
            path=self.root/relative
            if not path.exists():continue
            if path.stat().st_size>2*1024**2:raise ValueError('mark_snapshot_bound')
            raw=path.read_bytes()
            if self.mark_heads.get(relative)==raw:continue
            doc=json.loads(raw)
            stamp=doc.get('generated_at') or doc.get('updated_at')
            for row in doc.get('positions',[]):
                symbol=row.get('symbol')
                if symbol not in self.watches:continue
                position=row.get('position') or row
                price=position.get('markPrice')
                if price is None:continue
                self.write_record(dict(kind='existing_mark_snapshot',symbol=symbol,
                    price=price,owner_candidates=self.watches[symbol],source=relative,
                    source_generated_at=stamp,observed_at_ms=now_ms,
                    exchange_event_at_ms=None,complete_ticks=False))
            self.mark_heads[relative]=raw

    def write_record(self, item):
        self.sequence+=1
        line=(json.dumps(dict(schema='DemoPriceEvidenceV1',run_id=self.run_id,
                            sequence=self.sequence,**item),allow_nan=False,
                         separators=(',',':'))+'\n').encode()
        if len(line)>65536:raise ValueError('evidence_record_bound')
        if self.total_size+len(line)>self.config['total_bytes']:
            self.counters['quota_dropped']+=1
            raise ValueError('evidence_quota_exhausted_no_deletion')
        if self.handle is None or self.segment_size+len(line)>self.config['segment_bytes']:
            if self.handle:self.handle.close()
            if shutil.disk_usage(self.destination).free<1024**3:
                raise ValueError('evidence_low_disk_no_deletion')
            self.segment_number+=1
            path=self.destination/f'{self.run_id}-{self.segment_number:06d}.jsonl'
            self.handle=path.open('xb',buffering=65536)
            self.segment_size=0
        self.handle.write(line)
        self.segment_size+=len(line)
        self.total_size+=len(line)
        self.counters['written']+=1
        self.last_write_ms=int(time.time()*1000)

    def publish_status(self):
        health=dict(schema='DemoPriceEvidenceHealthV1',run_id=self.run_id,
            generated_at_ms=int(time.time()*1000),last_write_ms=self.last_write_ms,
            last_error=self.last_error,last_recovered_at_ms=self.last_recovered_at_ms,
            active_gap=self.active_gap,recent_gaps=list(self.recent_gaps),gap_count=self.gap_count)
        history=self.destination/'health_history_v1.json'
        encoded=json.dumps(health,sort_keys=True)
        if len(encoded.encode())>65536:raise ValueError('evidence_health_bound')
        health_temp=history.with_suffix('.tmp')
        health_temp.write_text(encoded,encoding='utf-8');health_temp.replace(history)
        path=self.destination/f'status-{self.run_id}.json'
        temp=path.with_suffix('.tmp')
        temp.write_text(json.dumps(self.status(),sort_keys=True),encoding='utf-8')
        temp.replace(path)

    def run(self):
        last_maintenance=0
        try:
            self.destination.mkdir(parents=True,exist_ok=True)
            # Exactly one in-process writer; no independent service is created.
            import fcntl
            self.writer_lock=(self.destination/'writer.lock').open('a+b')
            fcntl.flock(self.writer_lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            # Bounded aggregate usage; never silently prune old evidence.
            files=list(self.destination.glob('*.jsonl'))
            if len(files)>32768:raise ValueError('evidence_file_count_bound')
            self.total_size=sum(p.stat().st_size for p in files)
            self.load_health_history()
            while not self.stop_event.is_set():
                try:
                    now=int(time.time()*1000)
                    if now-last_maintenance>=2000:
                        self.refresh_owners(now)
                        self.capture_existing_marks(now)
                        if self.handle:self.handle.flush()
                        self.recover_error(now)
                        self.publish_status()
                        last_maintenance=now
                    item=self.queue.get(timeout=.2)
                    try:self.write_record(item)
                    finally:self.queue.task_done()
                except queue.Empty:continue
                except Exception as exc:
                    self.record_error(exc,int(time.time()*1000))
                    # Clear watches, not trading quotes, while storage is failing.
                    self.watches={}
                    if self.handle:
                        try:self.handle.close()
                        except OSError:pass
                        self.handle=None
                    try:self.publish_status()
                    except Exception:LOG.error('Demo price evidence status write failed')
                    self.stop_event.wait(2)
        except Exception as exc:
            self.record_error(exc,int(time.time()*1000))
            LOG.exception('Demo price evidence unavailable; trading unchanged')
        finally:
            if self.handle:self.handle.close()
            if self.writer_lock:self.writer_lock.close()

    def start(self):
        self.thread=threading.Thread(target=self.run,name='demo-evidence-writer',daemon=True)
        self.thread.start()
        return self


def start_evidence(root):
    """Explicit evidence-only config; absence preserves previous behavior."""
    path=Path(root)/'execution_layer_v4/config/demo_price_evidence_v1.json'
    if not path.exists():return None
    if path.stat().st_size>4096:raise ValueError('evidence_config_bound')
    config=json.loads(path.read_text())
    if config.get('enabled') is not True:return None
    return PriceEvidence(root,config).start()
