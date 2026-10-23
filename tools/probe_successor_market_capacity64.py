"""Sixteen actual GET-only market pairs, four at once; not signals or orders."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import json
from pathlib import Path
import time

from research_lab.cpc_successor_v1.entry_market_capture_capacity64 import ReadOnlyMarketCapture64
from research_lab.cpc_successor_v1.entry_market_capture_v2 import MarketReadFailure

ROOT=Path('/srv/ai-server/trading')


def main():
    settings=json.loads((ROOT/'execution_layer_v4/config/settings.json').read_text())
    capture=ReadOnlyMarketCapture64(settings)
    rows=[];started=time.perf_counter()
    try:
        with ThreadPoolExecutor(max_workers=4) as pool:
            for batch in range(4):
                at=time.perf_counter()
                futures=[pool.submit(capture,s) for s in ('BTCUSDT','ETHUSDT','DOTUSDT','LTCUSDT')]
                for symbol,future in zip(('BTCUSDT','ETHUSDT','DOTUSDT','LTCUSDT'),futures):
                    try:
                        value=future.result()
                        rows.append(dict(batch=batch,symbol=symbol,
                            completed_ms=round((time.perf_counter()-started)*1000),
                            request_counts=value['request_counts']))
                    except MarketReadFailure as exc:
                        rows.append(dict(batch=batch,symbol=symbol,error=str(exc),details=exc.details,
                            request_counts=getattr(exc,'request_counts',{})))
                rows[-1]['batch_ms']=round((time.perf_counter()-at)*1000)
                if any(r.get('error') for r in rows):break
    finally:
        capture.close()
    elapsed=round((time.perf_counter()-started)*1000)
    proof=dict(verified_at=datetime.now(timezone.utc).isoformat(),
        kind='ACTUAL_READ_ONLY_16_PAIR_TRANSPORT_NOT_NATURAL_BURST_OR_FILLS',
        elapsed_ms=elapsed,rows=rows,parallel_symbol_pairs=4,transport_thread_ceiling=8,
        public_depth_attempts=sum(r['request_counts'].get('public_depth_get_attempts',0) for r in rows),
        demo_fee_attempts=sum(r['request_counts'].get('demo_commission_get_attempts',0) for r in rows),
        sessions=len(capture.sessions),exchange_writes=0,
        read_transport_under_original15s=elapsed<15000 and len(rows)==16 and not any(r.get('error') for r in rows),
        caveat='Does not include receipt/pattern/publication/allocation/submit latency or prove16 natural candidates fill.')
    (ROOT/'research_lab/reports/successor_capacity64_read_transport_live.json').write_text(json.dumps(proof,indent=2))
    print(json.dumps(proof))
    if not proof['read_transport_under_original15s']:raise ValueError('capacity64_read_transport_not_accepted')


if __name__=='__main__':main()
