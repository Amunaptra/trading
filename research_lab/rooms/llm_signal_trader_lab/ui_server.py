#!/usr/bin/env python3
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[3]
ROOM = ROOT / "research_lab" / "rooms" / "llm_signal_trader_lab"
RUNTIME = ROOM / "runtime"
V4_RUNTIME = ROOT / "execution_layer_v4" / "runtime"
SIGNAL_EVENTS = RUNTIME / "llm_signal_funnel_events.jsonl"
V4_ORDER_INTENTS = V4_RUNTIME / "order_intents.jsonl"
V4_EXCHANGE_WRITES = V4_RUNTIME / "exchange_write_events.jsonl"
V4_POSITIONS_STATE = V4_RUNTIME / "positions_state.json"
TAIL_CACHE = {}


def parse_ts(value):
    if not value:
        return None
    try:
        val_str = str(value).replace("Z", "+00:00")
        return datetime.fromisoformat(val_str)
    except Exception:
        return None


def load_trusted_closed_cutoff():
    cutoff_path = Path("/srv/ai-server/trading/execution_layer_v4/runtime/v4_trusted_closed_cutoff.json")
    if not cutoff_path.exists():
        return None, False
    try:
        payload = json.loads(cutoff_path.read_text(encoding="utf-8-sig", errors="ignore"))
        cutoff_str = payload.get("cutoff_utc")
        enabled = bool(payload.get("enabled", True) and cutoff_str)
        if enabled:
            return cutoff_str, True
    except Exception:
        pass
    return None, False


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig", errors="ignore"))
    except Exception:
        return default


def iter_jsonl_reverse(path: Path, limit: int, max_bytes: int = 64 * 1024 * 1024):
    if not path.exists():
        return
    yielded = 0
    bytes_read = 0
    buffer = b""
    try:
        with path.open("rb") as handle:
            handle.seek(0, 2)
            position = handle.tell()
            while position > 0 and yielded < limit and bytes_read < max_bytes:
                read_size = min(1024 * 1024, position, max_bytes - bytes_read)
                position -= read_size
                handle.seek(position)
                chunk = handle.read(read_size)
                bytes_read += read_size
                parts = (chunk + buffer).split(b"\n")
                buffer = parts[0]
                for raw_line in reversed(parts[1:]):
                    if yielded >= limit:
                        break
                    raw_line = raw_line.strip()
                    if not raw_line:
                        continue
                    try:
                        item = json.loads(raw_line.decode("utf-8", errors="ignore"))
                    except Exception:
                        continue
                    if isinstance(item, dict):
                        yielded += 1
                        yield item
            if position == 0 and yielded < limit and buffer.strip():
                try:
                    item = json.loads(buffer.decode("utf-8", errors="ignore"))
                except Exception:
                    item = None
                if isinstance(item, dict):
                    yield item
    except Exception:
        return


def read_jsonl_tail(path: Path, limit: int = 50, max_bytes: int = 64 * 1024 * 1024):
    limit = max(1, int(limit))
    if not path.exists():
        return []
    try:
        stat = path.stat()
        cache_key = (stat.st_mtime_ns, stat.st_size, limit, max_bytes)
        cached = TAIL_CACHE.get(str(path))
        if cached and cached[0] == cache_key:
            return cached[1]
    except Exception:
        cache_key = None
    rows = list(iter_jsonl_reverse(path, limit, max_bytes))
    if cache_key:
        TAIL_CACHE[str(path)] = (cache_key, rows)
    return rows


def read_jsonl_all(path: Path):
    if not path.exists():
        return []
    rows = []
    try:
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.strip():
                rows.append(json.loads(line))
    except Exception:
        return rows
    return rows


def safe_float(value, default=0.0):
    try:
        if value is None or value == "":
            return default
        return float(value)
    except Exception:
        return default


def trade_notional(row):
    notional = safe_float(row.get("effective_notional_usdt") or row.get("notional") or row.get("notional_usdt"))
    return notional if notional > 0 else 100.0


def net_pnl_100_basis(row):
    net = safe_float(row.get("net_pnl"))
    return net * (100.0 / trade_notional(row))


def row_time(row, fields):
    for field in fields:
        value = row.get(field)
        if value is None:
            continue
        if field.endswith("_ms"):
            try:
                return datetime.fromtimestamp(float(value) / 1000.0, tz=timezone.utc)
            except Exception:
                continue
        parsed = parse_ts(value)
        if parsed:
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return None


def execution_identity(row):
    direct = str(row.get("execution_identity") or row.get("v4_execution_identity") or "")
    if direct:
        return direct
    plan = row.get("plan_snapshot") if isinstance(row.get("plan_snapshot"), dict) else {}
    return str(plan.get("execution_identity") or plan.get("v4_execution_identity") or "")


def build_execution_funnel(positions, closed_all):
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    reports = [
        row for row in read_jsonl_tail(SIGNAL_EVENTS, 900)
        if (row_time(row, ("generated_at",)) or datetime.min.replace(tzinfo=timezone.utc)) >= cutoff
    ]
    raw_signals = []
    for report in reports:
        generated_at = report.get("generated_at")
        for signal_row in report.get("signals") or []:
            if not isinstance(signal_row, dict):
                continue
            item = dict(signal_row)
            item["_generated_at"] = generated_at
            raw_signals.append(item)

    setup_counter = Counter()
    for signal_row in raw_signals:
        key = (
            str(signal_row.get("symbol") or "").upper(),
            str(signal_row.get("timeframe") or ""),
            str(signal_row.get("side") or "").lower(),
        )
        if all(key):
            setup_counter[key] += 1

    intents = []
    intent_client_ids = set()
    for row in iter_jsonl_reverse(V4_ORDER_INTENTS, 1600):
        created = row_time(row, ("created_at", "generated_at"))
        if created and created < cutoff:
            break
        identity = execution_identity(row)
        if not created or created < cutoff or not identity.startswith("llm_v4:"):
            continue
        intents.append(row)
        orders = row.get("orders") if isinstance(row.get("orders"), dict) else {}
        entry = orders.get("entry") if isinstance(orders.get("entry"), dict) else {}
        client_id = str(entry.get("newClientOrderId") or "")
        if client_id:
            intent_client_ids.add(client_id)
    intent_ids = {execution_identity(row) for row in intents if execution_identity(row)}

    entry_acks = set()
    for row in iter_jsonl_reverse(V4_EXCHANGE_WRITES, 5000):
        created = row_time(row, ("created_at_ms", "generated_at", "created_at"))
        if created and created < cutoff:
            break
        params = row.get("params") if isinstance(row.get("params"), dict) else {}
        client_id = str(params.get("newClientOrderId") or "")
        reduce_only = str(params.get("reduceOnly") or "").lower() in {"1", "true", "yes"}
        if (
            created
            and created >= cutoff
            and row.get("ok") is True
            and str(row.get("method") or "").upper() == "POST"
            and row.get("path") == "/fapi/v1/order"
            and client_id in intent_client_ids
            and not reduce_only
        ):
            entry_acks.add(client_id)

    state_rows = read_json(V4_POSITIONS_STATE, {"positions": []}).get("positions", [])
    protected_open = []
    fill_ids = set()
    for row in state_rows:
        identity = execution_identity(row)
        if not identity.startswith("llm_v4:"):
            continue
        if row.get("position_open"):
            fill_ids.add(identity)
        if row.get("position_open") and row.get("state") == "PROTECTED_OPEN":
            protected_open.append(row)
    for row in positions:
        identity = execution_identity(row)
        if str(row.get("paper_entry_state") or "") == "filled":
            fill_ids.add(identity or str(row.get("id") or ""))
    for row in closed_all:
        opened = row_time(row, ("opened_at", "closed_at"))
        identity = execution_identity(row)
        if opened and opened >= cutoff and identity.startswith("llm_v4:"):
            fill_ids.add(identity)

    top_repeats = [
        {
            "symbol": key[0],
            "timeframe": key[1],
            "side": key[2],
            "raw_signal_count": count,
            "repeat_count": count - 1,
        }
        for key, count in setup_counter.most_common(10)
        if count > 1
    ]
    latest_evidence = read_json(RUNTIME / "llm_evidence_latest.json", {})
    unique_setups = len(setup_counter)
    return {
        "horizon_hours": 24,
        "candidate_latest_cycle": len(latest_evidence.get("candidates") or []),
        "raw_signals": len(raw_signals),
        "unique_setups": unique_setups,
        "repeat_signals": max(0, len(raw_signals) - unique_setups),
        "v4_intents": len(intent_ids),
        "entry_acks": len(entry_acks),
        "fill_evidence": len(fill_ids),
        "protected_open": len(protected_open),
        "top_repeats": top_repeats,
        "source_note": "V4 intent, Binance entry ACK ve V4 fill/protection kaniti ayri sayilir.",
    }


def snapshot():
    positions = read_json(RUNTIME / "paper_positions.json", {"positions": []}).get("positions", [])
    closed_all_raw = read_jsonl_all(RUNTIME / "paper_closed_trades.jsonl")
    
    # Apply trusted closed cutoff milestone filter
    cutoff_str, cutoff_enabled = load_trusted_closed_cutoff()
    cutoff_dt = parse_ts(cutoff_str) if cutoff_enabled else None
    
    closed_all = []
    for x in closed_all_raw:
        if cutoff_enabled and cutoff_dt:
            close_time_str = x.get("closed_at") or x.get("updated_at") or x.get("opened_at")
            close_dt = parse_ts(close_time_str)
            if close_dt and close_dt >= cutoff_dt:
                closed_all.append(x)
        else:
            closed_all.append(x)
            
    closed = list(reversed(closed_all[-50:]))
    signals = read_json(RUNTIME / "llm_signals_latest.json", {})
    evidence = read_json(RUNTIME / "llm_evidence_latest.json", {})
    events = read_jsonl_tail(RUNTIME / "paper_lifecycle_events.jsonl", 100)
    status = read_json(RUNTIME / "llm_signal_trader_status.json", {})
    raw_net = sum(safe_float(x.get("net_pnl")) for x in closed_all)
    net = sum(net_pnl_100_basis(x) for x in closed_all)
    wins = sum(1 for x in closed_all if safe_float(x.get("net_pnl")) > 0)
    losses = sum(1 for x in closed_all if safe_float(x.get("net_pnl")) < 0)
    fixed_notional = 100.0
    closed_notional = len(closed_all) * fixed_notional
    open_pnl = sum(safe_float(x.get("unrealized_pnl")) for x in positions)
    funnel = build_execution_funnel(positions, closed_all)
    return {
        "ok": True,
        "status": status,
        "signals": signals,
        "positions": positions,
        "closed": closed,
        "events": events[:50],
        "evidence_candidates": (evidence.get("candidates") or [])[:30],
        "funnel": funnel,
        "metrics": {
            "open": len(positions),
            "closed": len(closed_all),
            "wins": wins,
            "losses": losses,
            "win_rate": round(wins / max(wins + losses, 1) * 100, 2),
            "closed_net": round(net, 6),
            "closed_raw_net": round(raw_net, 6),
            "closed_notional_usdt": round(closed_notional, 6),
            "closed_net_pct_of_100_notional": round(net / closed_notional * 100, 6) if closed_notional else 0,
            "notional_basis_usdt": fixed_notional,
            "open_pnl": round(open_pnl, 6),
        },
    }


HTML = r'''<!doctype html>
<html lang="tr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LLM Signal Trader Lab</title>
<style>
:root{--bg:#07111f;--panel:#101c2b;--line:#27415f;--text:#eaf2ff;--muted:#91a8c0;--green:#00e68a;--red:#ff5b7a;--blue:#69adff;--yellow:#ffd15c}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.4 system-ui,Segoe UI,Arial}header{padding:18px 22px;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;gap:16px;align-items:center}h1{margin:0;font-size:24px;letter-spacing:0}h2{font-size:16px;letter-spacing:0}.sub{color:var(--muted);font-size:12px}.wrap{padding:16px;display:grid;gap:14px}.grid{display:grid;grid-template-columns:repeat(4,minmax(140px,1fr));gap:10px}.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px;min-width:0}.label{color:var(--muted);font-size:11px;text-transform:uppercase}.val{font-size:24px;font-weight:800;margin-top:8px}.green{color:var(--green)}.red{color:var(--red)}.blue{color:var(--blue)}.yellow{color:var(--yellow)}table{width:100%;border-collapse:collapse;background:var(--panel);border:1px solid var(--line);border-radius:8px;overflow:hidden}th,td{padding:9px 10px;border-bottom:1px solid #203650;text-align:left;vertical-align:top;font-size:12px}th{background:#13243a;color:#9cc7ff}.scroll{max-height:420px;overflow:auto;border:1px solid var(--line);border-radius:8px}button{background:#10243b;color:var(--text);border:1px solid var(--line);border-radius:8px;padding:8px 12px;font-weight:700}.pill{display:inline-block;border:1px solid var(--line);border-radius:999px;padding:2px 8px}.muted{color:var(--muted)}.funnel-note{margin:0 0 10px;color:var(--muted);font-size:12px}@media(max-width:1100px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:560px){.grid{grid-template-columns:1fr}}
</style>
</head>
<body>
<header><div><h1>LLM Islem Hunisi</h1><div class="sub">LLM karari, V4 emir akisi ve Binance kaniti ayni ekranda.</div></div><button onclick="load()">Yenile</button></header>
<div class="wrap">
  <div class="grid" id="cards"></div>
  <section class="card"><h2>24 Saatlik Islem Hunisi</h2><p class="funnel-note" id="funnel-note"></p><div class="scroll"><table id="funnel"></table></div></section>
  <section class="card"><h2>Tekrarlanan Setuplar</h2><div class="scroll"><table id="repeats"></table></div></section>
  <section class="card"><h2>Son LLM Sinyalleri</h2><div class="scroll"><table id="signals"></table></div></section>
  <section class="card"><h2>Paper Acik Islemler</h2><div class="scroll"><table id="positions"></table></div></section>
  <section class="card"><h2>Paper Lifecycle Events</h2><div class="scroll"><table id="events"></table></div></section>
  <section class="card"><h2>Paper Kapananlar</h2><div class="scroll"><table id="closed"></table></div></section>
  <section class="card"><h2>Collector Aday Ozeti</h2><div class="scroll"><table id="evidence"></table></div></section>
</div>
<script>
function fmt(v,n=4){let x=Number(v);return Number.isFinite(x)?x.toFixed(n):'-'}
function cls(v){let x=Number(v);return x>0?'green':x<0?'red':'blue'}
function esc(s){return String(s??'-').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}
function legs(v){
 if(!Array.isArray(v)||!v.length)return '-';
 return v.map(x=>`${esc(x.name)} ${fmt((x.pct||0)*100,0)}% @ ${fmt(x.price,8)} = <span class="${cls(x.gross_pnl)}">${fmt(x.gross_pnl,3)}</span>`).join('<br>');
}
function table(id, cols, rows){
 let h='<tr>'+cols.map(c=>`<th>${c[0]}</th>`).join('')+'</tr>';
 h+=rows.map(r=>'<tr>'+cols.map(c=>`<td>${c[2]?c[2](r[c[1]],r):esc(r[c[1]])}</td>`).join('')+'</tr>').join('');
 document.getElementById(id).innerHTML=h;
}
async function load(){
 const d=await fetch('/api/snapshot').then(r=>r.json());
 const m=d.metrics||{}, st=d.status||{}, sig=d.signals||{}, f=d.funnel||{};
 document.getElementById('cards').innerHTML=[
  ['ADAY / SON CYCLE',f.candidate_latest_cycle??0,'blue'],['HAM SINYAL / 24S',f.raw_signals??0,'yellow'],
  ['BENZERSIZ SETUP / 24S',f.unique_setups??0,'blue'],['TEKRAR SINYAL / 24S',f.repeat_signals??0,'yellow'],
  ['V4 INTENT / 24S',f.v4_intents??0,'blue'],['BINANCE ENTRY ACK / 24S',f.entry_acks??0,'blue'],
  ['FILL KANITI / 24S',f.fill_evidence??0,'green'],['KORUMALI ACIK',f.protected_open??0,'green'],
  ['KAPANAN NET',fmt(m.closed_net,4)+' USDT',cls(m.closed_net)],['ACIK PNL',fmt(m.open_pnl,4)+' USDT',cls(m.open_pnl)],
  ['MODEL',st.model||'-','blue'],['DONGU DURUMU',st.status||'-','blue']
 ].map(c=>`<div class="card"><div class="label">${c[0]}</div><div class="val ${c[2]}">${esc(c[1])}</div></div>`).join('');
 document.getElementById('funnel-note').textContent=f.source_note||'';
 table('funnel', [['Asama','stage'],['Sayi','count'],['Anlami','meaning']], [
  {stage:'Aday',count:f.candidate_latest_cycle??0,meaning:'Son LLM dongusunde incelenen piyasa satiri'},
  {stage:'Ham sinyal',count:f.raw_signals??0,meaning:'24 saatte uretilen tum LLM sinyalleri'},
  {stage:'Benzersiz setup',count:f.unique_setups??0,meaning:'Coin + zaman dilimi + yon bazinda tekil sinyal'},
  {stage:'V4 intent',count:f.v4_intents??0,meaning:'V4 tarafinda emir planina donusen benzersiz setup'},
  {stage:'Binance entry ACK',count:f.entry_acks??0,meaning:'Borsanin kabul ettigi entry emir yazimi'},
  {stage:'Fill kaniti',count:f.fill_evidence??0,meaning:'V4 pozisyonu veya kapanis kaydiyla doldugu kanitlanan emir'},
  {stage:'Korumali acik',count:f.protected_open??0,meaning:'Borsada acik ve stop/TP korumasi gorulen LLM pozisyonu'}
 ]);
 table('repeats', [['Coin','symbol'],['TF','timeframe'],['Yon','side'],['Ham sinyal','raw_signal_count'],['Tekrar','repeat_count']], f.top_repeats||[]);
 table('signals', [['Coin','symbol'],['TF','timeframe'],['Side','side'],['Entry','entry',(v)=>fmt(v,8)],['Stop','stop',(v)=>fmt(v,8)],['TP1','tp1',(v)=>fmt(v,8)],['TP2','tp2',(v)=>fmt(v,8)],['Conf','confidence',(v)=>fmt(v,2)],['Reason','reason',(v)=>Array.isArray(v)?esc(v.join('; ')):esc(v)]], sig.signals||[]);
 table('positions', [['Coin','symbol'],['TF','timeframe'],['Side','side'],['Entry','entry',(v)=>fmt(v,8)],['Last','last_price',(v)=>fmt(v,8)],['Stop','stop',(v)=>fmt(v,8)],['TP1','tp1',(v)=>fmt(v,8)],['TP1 Hit','tp1_touched',(v)=>v?'yes':'-'],['BE','be_active',(v)=>v?'on':'-'],['TP2','tp2',(v)=>fmt(v,8)],['Hi','last_high_since_open',(v)=>fmt(v,8)],['Lo','last_low_since_open',(v)=>fmt(v,8)],['PnL','unrealized_pnl',(v)=>`<span class="${cls(v)}">${fmt(v,4)}</span>`],['Opened','opened_at']], d.positions||[]);
 table('events', [['Time','event_at'],['Type','type'],['Coin','symbol'],['TF','timeframe'],['Side','side'],['Price','price',(v,r)=>fmt(v??r.exit??r.new_stop,8)],['Net','net_pnl',(v)=>v==null?'-':`<span class="${cls(v)}">${fmt(v,4)}</span>`]], d.events||[]);
 table('closed', [['Coin','symbol'],['TF','timeframe'],['Side','side'],['Outcome','outcome'],['Entry','entry',(v)=>fmt(v,8)],['Exit','exit',(v)=>fmt(v,8)],['TP1 Hit','tp1_touched',(v)=>v?'yes':'-'],['BE','be_active',(v)=>v?'yes':'-'],['Net','net_pnl',(v)=>`<span class="${cls(v)}">${fmt(v,4)}</span>`],['Legs','realized_legs',(v)=>legs(v)],['Closed','closed_at']], d.closed||[]);
 table('evidence', [['Coin','symbol'],['TF','timeframe'],['Trend','trend'],['Last','last',(v)=>fmt(v,8)],['RSI','rsi14',(v)=>fmt(v,1)],['C3%','change_3',(v)=>fmt(v,3)],['C6%','change_6',(v)=>fmt(v,3)],['Spread bps','spread_bps',(v)=>fmt(v,2)],['Score','rank_score',(v)=>fmt(v,3)]], d.evidence_candidates||[]);
}
load(); setInterval(load,15000);
</script>
</body>
</html>'''


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, content_type: str):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/snapshot":
            self._send(200, json.dumps(snapshot(), ensure_ascii=False).encode(), "application/json; charset=utf-8")
        elif path == "/api/health":
            self._send(200, b'{"ok":true,"service":"llm_signal_trader_lab_ui"}', "application/json")
        else:
            self._send(200, HTML.encode(), "text/html; charset=utf-8")

    def log_message(self, fmt, *args):
        return


def main():
    server = ThreadingHTTPServer(("0.0.0.0", 8097), Handler)
    print("LLM Signal Trader Lab UI listening on 0.0.0.0:8097", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
