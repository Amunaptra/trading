"""Separate cold funding evidence journal. Never opens the reservation ledger.

Complete interval plus its events commit atomically. Coverage is evidence of a
complete read, not final exchange settlement. Historical timestamps stay true.
"""
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import sqlite3


class FundingHistory:
    def __init__(self, path):
        path=Path(path)
        if path.name != 'successor_funding_history.sqlite3':
            raise ValueError('dedicated_funding_journal_required')
        self.db=sqlite3.connect(path, timeout=1)
        self.db.execute('PRAGMA journal_mode=WAL')
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.executescript('''
        CREATE TABLE IF NOT EXISTS receipts (
          receipt_hash TEXT PRIMARY KEY, start_ms INTEGER NOT NULL,
          end_ms INTEGER NOT NULL, observed_ms INTEGER NOT NULL,
          source_sha256 TEXT NOT NULL, event_count INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS events (
          tran_id TEXT PRIMARY KEY, symbol TEXT NOT NULL, time_ms INTEGER NOT NULL,
          income_usdt TEXT NOT NULL, receipt_hash TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS funding_event_time ON events(time_ms);
        CREATE TABLE IF NOT EXISTS coverage (
          start_ms INTEGER PRIMARY KEY, end_ms INTEGER NOT NULL,
          evidence_observed_ms INTEGER NOT NULL);
        ''')

    def close(self):
        self.db.close()

    def commit(self, rows, *, start_ms, end_ms, observed_ms, complete,
               source_sha256, before_commit=None):
        if (complete is not True or any(type(v) is not int for v in
                (start_ms,end_ms,observed_ms)) or not 0<start_ms<=end_ms<=observed_ms):
            raise ValueError('complete_verified_interval_required')
        if (not isinstance(source_sha256,str) or len(source_sha256)!=64
                or any(c not in '0123456789abcdef' for c in source_sha256)):
            raise ValueError('source_digest_required')
        if not isinstance(rows,list) or len(rows)>16000:
            raise ValueError('bounded_income_rows_required')
        events={}
        for row in rows:
            identity=row.get('tranId');stamp=row.get('time');symbol=row.get('symbol')
            if (type(identity) is not int or identity<=0 or type(stamp) is not int
                    or not start_ms<=stamp<=end_ms or not isinstance(symbol,str)
                    or not symbol or row.get('asset')!='USDT'
                    or row.get('incomeType')!='FUNDING_FEE'):
                raise ValueError('exact_funding_event_required')
            try:
                raw_income=str(row.get('income'))
                if len(raw_income)>128:raise ValueError('bounded_income_required')
                value=Decimal(raw_income)
                if not value.is_finite():raise ValueError('finite_income_required')
                if not -64<=value.as_tuple().exponent<=32 or len(value.as_tuple().digits)>96:
                    raise ValueError('bounded_income_required')
            except InvalidOperation:
                raise ValueError('finite_income_required') from None
            # Decimal.normalize can round through the active precision context.
            income=format(value,'f')
            if '.' in income:income=income.rstrip('0').rstrip('.')
            if value==0:income='0'
            event=(symbol,stamp,income)
            key=str(identity)
            if key in events and events[key]!=event:
                raise ValueError('conflicting_duplicate_income')
            events[key]=event
        payload=dict(start_ms=start_ms,end_ms=end_ms,observed_ms=observed_ms,
                     source_sha256=source_sha256,events=sorted(events.items()))
        receipt=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            # A later complete overlapping read cannot silently lose an event.
            existing=self.db.execute('SELECT tran_id,symbol,time_ms,income_usdt FROM events '
                'WHERE time_ms BETWEEN ? AND ?', (start_ms,end_ms)).fetchall()
            for key,symbol,stamp,income in existing:
                if events.get(key)!=(symbol,stamp,income):
                    raise ValueError('overlapping_income_history_changed')
            for key,event in events.items():
                old=self.db.execute('SELECT symbol,time_ms,income_usdt FROM events WHERE tran_id=?',
                                    (key,)).fetchone()
                if old is not None and old!=event:
                    raise ValueError('income_identity_conflict')
                self.db.execute('INSERT OR IGNORE INTO events VALUES (?,?,?,?,?)',
                                (key,*event,receipt))
            self.db.execute('INSERT OR IGNORE INTO receipts VALUES (?,?,?,?,?,?)',
                (receipt,start_ms,end_ms,observed_ms,source_sha256,len(events)))
            overlaps=self.db.execute('SELECT start_ms,end_ms,evidence_observed_ms FROM coverage '
                'WHERE start_ms<=? AND end_ms>=?', (end_ms+1,start_ms-1)).fetchall()
            lo=min([start_ms]+[r[0] for r in overlaps])
            hi=max([end_ms]+[r[1] for r in overlaps])
            # Conservative timestamp, never relabel old evidence as fresh.
            evidence=min([observed_ms]+[r[2] for r in overlaps])
            for old_start,_,_ in overlaps:
                self.db.execute('DELETE FROM coverage WHERE start_ms=?',(old_start,))
            self.db.execute('INSERT INTO coverage VALUES (?,?,?)',(lo,hi,evidence))
            if before_commit:before_commit()
        return dict(receipt_hash=receipt,event_count=len(events),exchange_writes=0,
                    ownership_ledger_writes=0)

    def interval(self, start_ms, end_ms):
        if (type(start_ms) is not int or type(end_ms) is not int
                or not 0<start_ms<=end_ms):
            raise ValueError('valid_owner_interval_required')
        covered=self.db.execute('SELECT evidence_observed_ms FROM coverage '
            'WHERE start_ms<=? AND end_ms>=?',(start_ms,end_ms)).fetchone()
        if not covered:
            return dict(status='MISSING_COVERAGE',funding_cash_flow_usdt=None,
                        transactions=[],final_settlement=False)
        rows=self.db.execute('SELECT tran_id,symbol,time_ms,income_usdt FROM events '
            'WHERE time_ms BETWEEN ? AND ? ORDER BY time_ms,tran_id LIMIT 16001',
            (start_ms,end_ms)).fetchall()
        if len(rows)>16000:raise ValueError('bounded_history_projection_required')
        return dict(status='VERIFIED_HISTORICAL_INTERVAL',
            evidence_observed_ms=covered[0],final_settlement=False,
            transactions=[dict(tran_id=r[0],symbol=r[1],time_ms=r[2],income_usdt=r[3]) for r in rows])


def seed_receipt(history, receipt, now_ms):
    """Seed only a currently validated complete receipt; retain all raw events."""
    from execution_layer_v4.src.successor_funding_projection import index_receipt
    owners,asof=index_receipt(receipt,now_ms)
    events={}
    for row in [event for owner in owners.values() for event in owner.get('transactions',[])]+receipt.get('unallocated_income',[]):
        key=row.get('tran_id')
        if not isinstance(key,str) or not key.isdigit() or int(key)<=0:
            raise ValueError('lossless_seed_identity_required')
        raw=dict(tranId=int(key),time=row.get('time_ms'),symbol=row.get('symbol'),
            income=row.get('income_usdt'),asset='USDT',incomeType='FUNDING_FEE')
        if key in events and events[key]!=raw:
            raise ValueError('conflicting_seed_event')
        events[key]=raw
    if (type(receipt.get('unique_income_rows')) is not int
            or len(events)!=receipt['unique_income_rows']):
        raise ValueError('conserved_seed_event_count_required')
    source=hashlib.sha256(json.dumps(receipt,sort_keys=True).encode()).hexdigest()
    return history.commit(list(events.values()),start_ms=receipt['window_start_ms'],
        end_ms=asof,observed_ms=asof,complete=True,source_sha256=source)
