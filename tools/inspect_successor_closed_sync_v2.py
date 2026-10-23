"""RO closure diagnostics; reuse canonical projector without writing history."""
import json
from pathlib import Path
import sqlite3
from execution_layer_v4 import sync_closed_trades_once as sync


def main():
    root=Path('/srv/ai-server/trading');runtime=root/'execution_layer_v4/runtime'
    settings=json.loads((root/'execution_layer_v4/config/settings.json').read_text())
    intents=sync.read_jsonl_tail(runtime/'order_intents.jsonl',120)
    new=[(i,r) for i,r in enumerate(intents) if r.get('engine')=='cpc_successor_entry_v2']
    all_intents=intents+sync.load_cpc_runtime_intents(root)
    next_bounds=sync.next_intent_bounds(all_intents);actual_bounds=sync.actual_submit_bounds(all_intents,runtime)
    print(json.dumps(dict(new_intents=[dict(index=i,created_at=r['created_at'],hash=r['plan_hash'],
        next_bound=next_bounds.get(i),actual_bound=actual_bounds.get(i),priority=sync.closed_sync_priority(r)) for i,r in new],
        current_report={k:v for k,v in json.loads((runtime/'closed_trades_report.json').read_text()).items() if k in ('updated_at','fresh_count','count')})),flush=True)
    existing=sync.read_jsonl(runtime/'closed_trades.jsonl',100000)
    rows=sync.build_closed_rows(settings,known_closed_plan_hashes={r['plan_hash'] for r in existing})
    selected=[r for r in rows if r.get('engine')=='cpc_successor_entry_v2']
    print(json.dumps(dict(projected_successor_rows=selected)),flush=True)


if __name__=='__main__':main()
