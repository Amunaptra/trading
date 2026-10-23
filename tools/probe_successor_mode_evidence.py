"""Compare two signed Demo mode evidence sources without logging account data."""
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from datetime import datetime,timezone
import json
from pathlib import Path
import time
from execution_layer_v4.src.successor_demo_transport_v2 import DemoTransport


def main():
    root=Path('/srv/ai-server/trading')
    client=DemoTransport(json.loads((root/'execution_layer_v4/config/settings.json').read_text()))
    deadline=int(time.time()*1000)+14000
    def read(path):
        began=time.perf_counter()
        with client.read_deadline(deadline):reply=client.demo_get(path)
        return reply,round((time.perf_counter()-began)*1000)
    with ThreadPoolExecutor(max_workers=2) as pool:
        account_job=pool.submit(read,'/fapi/v2/account')
        mode_job=pool.submit(read,'/fapi/v1/positionSide/dual')
        account,account_ms=account_job.result(timeout=20)
        mode,mode_ms=mode_job.result(timeout=20)
    positions=(account.get('data') or {}).get('positions') if account.get('ok') is True else None
    counts=Counter(str(row.get('positionSide')) if isinstance(row,dict) else 'INVALID_ROW'
                   for row in positions) if isinstance(positions,list) else {}
    mode_data=mode.get('data') or {}
    mode_error=mode.get('error') or {}
    code=mode_error.get('code') if isinstance(mode_error,dict) else None
    if not isinstance(code,(str,int)) or len(str(code))>64:code=None
    result=dict(at_utc=datetime.now(timezone.utc).isoformat(),account_ok=account.get('ok') is True,
        account_ms=account_ms,account_position_count=len(positions) if isinstance(positions,list) else None,
        account_position_side_counts=dict(counts),explicit_mode_ok=mode.get('ok') is True,
        explicit_mode_ms=mode_ms,explicit_dual_side=mode_data.get('dualSidePosition') if mode.get('ok') is True else None,
        explicit_mode_error_code=code,exchange_writes=0,live_policy_changed=False,
        raw_account_or_signed_request_logged=False)
    report=root/'research_lab/reports'/('successor_mode_evidence_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    report.write_text(json.dumps(result,indent=2))
    print(json.dumps(dict(report=str(report),**result)),flush=True)


if __name__=='__main__':main()
