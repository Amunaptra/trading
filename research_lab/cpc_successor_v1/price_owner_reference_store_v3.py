"""SQLite adapter for the EXISTING price owner and causal frozen references.

No order/admission authority or new service. Indexed reference lookup avoids
unbounded in-memory history; context refresh cannot create a price birth.
Trusted caller owns fresh-receipt validation and source publication.
"""
from contextlib import closing
from decimal import Decimal,InvalidOperation
import json
from pathlib import Path
import sqlite3
from . import price_hierarchy_owner_v3 as owner
from .entry_window_contract_v3 import reference_coverage

SCHEMA='SuccessorPriceOwnerReferenceStoreV3.1'

def price_key(value):
    if isinstance(value,bool):raise ValueError('boolean_reference_price')
    try:n=Decimal(str(value))
    except InvalidOperation:raise ValueError('reference_price_invalid') from None
    if not n.is_finite() or n<=0:raise ValueError('reference_price_invalid')
    _,digits,exponent=n.as_tuple();digits=list(digits)
    while len(digits)>1 and digits[-1]==0:digits.pop();exponent+=1
    if len(digits)>64 or not -1000000<exponent<1000000:raise ValueError('decimal_encoding_resource_bound')
    canonical=str(Decimal((0,tuple(digits),exponent)))
    return canonical,len(digits)+exponent,''.join(map(str,digits)).ljust(64,'0')

class PriceReferenceStore:
    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(self.connect()) as db:
            tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            if tables:
                if 'metadata' not in tables:raise ValueError('foreign_database_not_source_store')
                row=db.execute("SELECT value FROM metadata WHERE key='schema'").fetchone()
                if not row or row[0]!=SCHEMA:raise ValueError('reference_store_schema_drift')
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript('''CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS owners(symbol TEXT PRIMARY KEY,payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS live_closes(symbol TEXT PRIMARY KEY,close INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS refs(symbol TEXT NOT NULL,side TEXT NOT NULL,context INTEGER NOT NULL,
                    price TEXT NOT NULL,price_order INTEGER NOT NULL,price_digits TEXT NOT NULL,observed INTEGER NOT NULL,
                    PRIMARY KEY(symbol,side,context));
                CREATE INDEX IF NOT EXISTS refs_nearest ON refs(symbol,side,price_order,price_digits,observed);
                CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,symbol TEXT NOT NULL,close INTEGER NOT NULL,
                    payload TEXT NOT NULL,published INTEGER NOT NULL DEFAULT 0);
                CREATE INDEX IF NOT EXISTS events_pending ON events(published,close,id);''')
            row=db.execute("SELECT value FROM metadata WHERE key='schema'").fetchone()
            if row and row[0]!=SCHEMA:raise ValueError('reference_store_schema_drift')
            db.execute("INSERT OR IGNORE INTO metadata VALUES('schema',?)",(SCHEMA,));db.commit()

    def connect(self):
        db=sqlite3.connect(self.path,timeout=2)
        db.execute('PRAGMA busy_timeout=2000');db.execute('PRAGMA synchronous=FULL')
        return db

    def load(self,symbol,*,as_of_ms):
        with closing(self.connect()) as db:
            row=db.execute('SELECT payload FROM owners WHERE symbol=?',(symbol,)).fetchone()
        if not row:raise ValueError('price_owner_not_initialized')
        return owner.restore(json.loads(row[0]),as_of_ms=as_of_ms)

    def apply_batch(self,items):
        """Atomic bounded price/context/reference updates. No exchange IO.

        warm-up bars can advance ownership but must not expose old births.
        Repeated bars expose no new event; storage is not order-delivery proof.
        """
        if not isinstance(items,list) or not 1<=len(items)<=64:raise ValueError('price_batch_bound')
        outcomes=[]
        with closing(self.connect()) as db:
            db.execute('BEGIN IMMEDIATE')
            try:
                for item in items:
                    symbol=item['symbol'];at=item['as_of_ms']
                    if not isinstance(symbol,str) or not symbol.isalnum() or not 1<=len(symbol)<=32 or type(at)is not int:
                        raise ValueError('price_request_identity')
                    row=db.execute('SELECT payload FROM owners WHERE symbol=?',(symbol,)).fetchone()
                    if row:state=owner.restore(json.loads(row[0]),as_of_ms=at)
                    else:state=owner.create(symbol,context_close=item['context_close'],as_of_ms=at)
                    if 'context_close' in item:state=owner.refresh_context(state,item['context_close'],as_of_ms=at)
                    references=item.get('references',[])
                    if not isinstance(references,list) or len(references)>720:raise ValueError('reference_request_bound')
                    for ref in references:
                        context=ref['decision_time'];observed=ref['as_of_ms'];side=ref['side']
                        if (ref.get('schema_version')!='CPCSuccessorEntryWindowV2' or ref.get('symbol')!=symbol
                                or side not in ('long','short') or ref.get('runtime_authority')!='NONE'
                                or ref.get('execution_authority')!='NONE' or ref.get('eligible_for_execution') is not False
                                or type(context)is not int or context<0 or (context+1)%3600000
                                or type(observed)is not int or not context<=observed<=at
                                or context>state.context_close or ref.get('base_close_time')!=context):
                            raise ValueError('causal_frozen_reference_required')
                        price,order,digits=price_key(ref['frozen_breakout_level'])
                        old=db.execute('SELECT price,observed FROM refs WHERE symbol=? AND side=? AND context=?',
                            (symbol,side,context)).fetchone()
                        if old and old[0]!=price:raise ValueError('frozen_context_price_conflict')
                        db.execute('INSERT INTO refs VALUES(?,?,?,?,?,?,?) ON CONFLICT(symbol,side,context) DO UPDATE SET observed=min(observed,excluded.observed)',
                            (symbol,side,context,price,order,digits,observed))
                    events=()
                    if 'bar' in item:
                        raw=item['bar']
                        if (raw.get('symbol',symbol)!=symbol or raw.get('closed',True) is not True
                                or raw.get('timeframe','5m')!='5m'
                                or raw.get('market_environment','binance_usdm_public')!='binance_usdm_public'):
                            raise ValueError('foreign_or_unclosed_price_receipt')
                        if 'received_at_ms' in raw and (type(raw['received_at_ms'])is not int
                                or not raw['close_time']<raw['received_at_ms']<=at):raise ValueError('future_price_receipt')
                        transition=owner.consume(state,item['bar'],as_of_ms=at);state=transition.owner
                        emit=item.get('emit_new_events',True)
                        if type(emit)is not bool:raise ValueError('price_event_mode_invalid')
                        if emit:
                            events=transition.new_events
                            if transition.consumed_new_price:
                                db.execute('INSERT INTO live_closes VALUES(?,?) ON CONFLICT(symbol) DO UPDATE SET close=excluded.close',
                                    (symbol,item['bar']['close_time']))
                    payload=json.dumps(owner.checkpoint(state),sort_keys=True,separators=(',',':'),allow_nan=False)
                    db.execute('INSERT INTO owners VALUES(?,?) ON CONFLICT(symbol) DO UPDATE SET payload=excluded.payload',(symbol,payload))
                    for event in events:
                        source=dict(schema_version='SuccessorPriceOwnedSourceEventV3',symbol=symbol,
                            original_close_time=item['bar']['close_time'],event=event,runtime_authority='NONE',
                            execution_authority='NONE',eligible_for_execution=False,economic_validation=False)
                        identity=owner.digest(source)
                        db.execute('INSERT OR IGNORE INTO events(id,symbol,close,payload) VALUES(?,?,?,?)',
                            (identity,symbol,item['bar']['close_time'],json.dumps(source,sort_keys=True,separators=(',',':'))))
                    outcomes.append(dict(owner=state,new_events=events,context_only='bar' not in item,
                        runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False))
                db.commit()
            except BaseException:db.rollback();raise
        return outcomes

    def forward_close(self,symbol):
        with closing(self.connect()) as db:
            db.execute('PRAGMA query_only=ON')
            row=db.execute('SELECT close FROM live_closes WHERE symbol=?',(symbol,)).fetchone()
        return row[0] if row else None

    def pending_events(self,*,first_close,last_close,limit=64):
        """Original clocks survive retry. Caller applies the original source TTL.

        This does not grant financial authority or an exactly-once order claim.
        Older events are audit history, not newly timed entry opportunities.
        """
        if (type(first_close)is not int or type(last_close)is not int or first_close>last_close
                or type(limit)is not int or not 1<=limit<=64):raise ValueError('pending_source_event_bound')
        with closing(self.connect()) as db:
            db.execute('PRAGMA query_only=ON')
            rows=db.execute('SELECT id,payload FROM events WHERE published=0 AND close>=? AND close<=? ORDER BY close,id LIMIT ?',
                (first_close,last_close,limit)).fetchall()
        return [dict(event_id=identity,source=json.loads(payload)) for identity,payload in rows]

    def acknowledge_events(self,identities):
        if not isinstance(identities,list) or len(identities)>64 or any(not isinstance(i,str) or len(i)!=64 for i in identities):
            raise ValueError('source_ack_bound')
        with closing(self.connect()) as db:
            db.execute('BEGIN IMMEDIATE')
            try:
                for identity in identities:
                    if db.execute('SELECT 1 FROM events WHERE id=?',(identity,)).fetchone() is None:raise ValueError('unknown_source_ack')
                    db.execute('UPDATE events SET published=1 WHERE id=?',(identity,))
                db.commit()
            except BaseException:db.rollback();raise

    def coverage(self,window,*,as_of_ms):
        """Nearest exact-decimal prior bound, read through a bounded indexed API."""
        _,order,digits=price_key(window['signal_reference']);side=window['side']
        if side not in ('long','short'):raise ValueError('reference_side_invalid')
        comparison,direction=('>','ASC') if side=='long' else ('<','DESC')
        with closing(self.connect()) as db:
            db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
            params=(window['symbol'],side,window['decision_time'],as_of_ms)
            known=db.execute('SELECT 1 FROM refs WHERE symbol=? AND side=? AND context<? AND observed<=? LIMIT 1',params).fetchone()
            row=db.execute('SELECT context,price,observed FROM refs WHERE symbol=? AND side=? AND context<? AND observed<=? '
                f'AND (price_order,price_digits){comparison}(?,?) ORDER BY price_order {direction},price_digits {direction},observed {direction} LIMIT 1',
                (*params,order,digits)).fetchone()
            db.rollback()
        references=None if not known else []
        if row:
            references=[dict(schema_version='CPCSuccessorEntryWindowV2',symbol=window['symbol'],side=side,
                decision_time=row[0],base_close_time=row[0],as_of_ms=row[2],frozen_breakout_level=row[1],
                runtime_authority='NONE',execution_authority='NONE',eligible_for_execution=False)]
        result=reference_coverage(window,references,as_of_ms)
        result['reference_lookup']='INDEXED_NEAREST_PRIOR_NOT_RAW_EVENT_LOG'
        result['price_owned_entry_policy_installed']=False
        return result

    def nearby_references(self,symbol,side,entry,*,context_close,as_of_ms,limit=16):
        """Bounded physical-reference candidates around price, including current context.

        These are inputs to price cross/rejection logic, not source births.
        Known range boundaries are not automatically validated economic S/R.
        """
        if side not in ('long','short') or type(limit)is not int or not 1<=limit<=32:raise ValueError('reference_projection_bound')
        _,order,digits=price_key(entry);out=[]
        with closing(self.connect()) as db:
            db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
            for comparison,direction in (('<=','DESC'),('>','ASC')):
                rows=db.execute('SELECT context,price,observed FROM refs WHERE symbol=? AND side=? AND context<=? AND observed<=? '
                    f'AND (price_order,price_digits){comparison}(?,?) ORDER BY price_order {direction},price_digits {direction},observed {direction} LIMIT ?',
                    (symbol,side,context_close,as_of_ms,order,digits,limit)).fetchall()
                out.extend(dict(kind='OBSERVED_FROZEN_RANGE_REFERENCE',context_close=r[0],price=r[1],observed_at_ms=r[2]) for r in rows)
            db.rollback()
        return out
