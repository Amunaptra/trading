"""Bounded read-only evidence; no account writes or historical hot reads."""
from datetime import datetime,timezone
import json
from pathlib import Path
import sqlite3
import urllib.request

ROOT=Path('/srv/ai-server/trading')
def main():
    with urllib.request.urlopen('http://192.168.100.197:8094/api/cpc/coverage/overview',timeout=8) as response:
        ui=json.load(response)
    s=json.loads((ROOT/'research_lab/runtime/entry_v2_coverage/status.json').read_text())
    with sqlite3.connect('file:'+str(ROOT/'execution_layer_v4/runtime/successor_reservations_v2.sqlite3')+'?mode=ro',uri=True) as db:
        active=db.execute("SELECT count(*) FROM reservations WHERE state IN ('RESERVED','SUBMITTING','OUTCOME_UNKNOWN','FILLED')").fetchone()[0]
    result=dict(at=datetime.now(timezone.utc).isoformat(),read_only=True,
        ui={k:ui.get(k) for k in ('source_available','health_state','symbol_count','context_ready_count',
            'missing_context_symbols','source_age_seconds','diagnostics','demo_execution')},
        source_context_errors=s.get('context_errors'),source_rest_error=s.get('rest_error'),
        history_pending=len(s.get('pending_history_repairs',{})),
        history_pending_head=list(s.get('pending_history_repairs',{}))[:3],
        source_counts=s.get('counters'),active_reservations=active)
    # Execution summary only; do not copy rows or credential-bearing settings.
    if isinstance(result['ui'].get('demo_execution'),dict):
        execution=result['ui']['demo_execution']
        result['ui']['demo_execution']={k:execution.get(k) for k in ('available','state','orders_enabled','symbol_count','source_handoff_state')}
    print(json.dumps(result))

if __name__=='__main__':main()
