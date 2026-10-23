"""Bounded cold-path source/ownership evidence. No exchange calls or runtime writes."""
from datetime import datetime, timezone
import json
from pathlib import Path
import time

from research_lab.alpha_program_v1.shared_public_store import SharedPublicStore
from research_lab.alpha_program_v1.cpc_feature_snapshot import _bars
from research_lab.cpc_successor_v1.causal_structure import MINIMUM_1H_BARS, HOUR_MS

ROOT = Path('/srv/ai-server/trading')


def bounded(path, maximum):
    with path.open('rb') as stream:
        raw=stream.read(maximum+1)
    if len(raw)>maximum:
        raise ValueError('cold_evidence_byte_bound')
    return json.loads(raw)


def main():
    at=int(time.time()*1000)
    status=bounded(ROOT/'research_lab/runtime/entry_v2_coverage/status.json',8*1048576)
    decision=(at//HOUR_MS)*HOUR_MS-1
    gaps=[]
    with SharedPublicStore(ROOT,readonly=True) as store:
        for symbol in status['missing_context_symbols']:
            values=store.db.execute(
                "SELECT payload FROM observations WHERE kind='klines' AND symbol=? AND event>=? "
                "AND event<=? AND json_extract(payload,'$.received_at_ms')<=? ORDER BY event,ref LIMIT 5001",
                (symbol,decision-(MINIMUM_1H_BARS-1)*HOUR_MS,decision,at)).fetchall()
            if len(values)>5000:
                gaps.append(dict(symbol=symbol,state='DIAGNOSTIC_ROW_BOUND_EXCEEDED'))
                continue
            rows=[json.loads(row[0]) for row in values]
            bars,conflicts=_bars(rows,symbol,decision,at)
            gaps.append(dict(symbol=symbol,raw_observations=len(rows),canonical_bars=len(bars),
                required_bars=MINIMUM_1H_BARS,conflicts=len(conflicts),
                missing_bars=MINIMUM_1H_BARS-len(bars),
                state='CONFLICT' if conflicts else 'INSUFFICIENT_CANONICAL_HISTORY' if len(bars)!=MINIMUM_1H_BARS else 'READY_ON_RECHECK'))
    proof=dict(at_utc=datetime.now(timezone.utc).isoformat(),exchange_calls=0,financial_writes=0,
        source_generated_at_ms=status['generated_at_ms'],source_age_ms=at-status['generated_at_ms'],
        source_health=status['health_state'],source_health_reasons=status['health_reasons'],
        scope=len(status['symbols']),history_repairs_remaining=len(status['pending_history_repairs']),
        history_checkpoint=status['history_checkpoint'],close_processing=status['close_processing'],
        history_conflicts=status['admission']['conflicted_symbols'],context_gaps=gaps,
        full_stability_proven=False)
    path=ROOT/'research_lab/reports'/('successor_stability_snapshot_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    path.write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(report=str(path),**proof),ensure_ascii=False),flush=True)


if __name__=='__main__':
    main()
