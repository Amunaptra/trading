"""One-off read-only capture of actual 5m close arrivals and evaluation timing.

Does not relax the verifier, alter source state, or contact the exchange.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time

from tools.verify_successor_full_universe import bounded_load, SOURCE, MEMBERSHIP


def close_evidence(member, source, at_ms):
    close = ((at_ms + 1) // 300000) * 300000 - 1
    published_close = source.get('close_processing', {}).get('current_close_time')
    active = set(member['symbols']) - set(source.get('inactive_symbols', {}))
    missing = sorted(set(source.get('missing_current_closed_symbols', [])) & active)
    current = {s: r for s, r in source.get('latest_results', {}).items()
               if s in active and r.get('close_time') == close}
    timings = {s: r.get('close_to_evaluation_ms') for s, r in current.items()}
    late = {s: v for s, v in timings.items() if type(v) is int and v > 15000}
    same_cohort = published_close == close
    return dict(at_ms=at_ms, close_time=close, elapsed_since_close_ms=at_ms-close,
                source_generated_at_ms=source.get('generated_at_ms'),
                source_cohort_matches=same_cohort, active_count=len(active),
                missing_symbols=missing if same_cohort else None,
                evaluated_count=len(current), late_evaluations=late,
                max_evaluation_ms=max((v for v in timings.values() if type(v) is int), default=None),
                deadline_elapsed=at_ms-close > 15000,
                all_closes_observed=same_cohort and not missing,
                connected=source.get('connected'),
                subscription_acknowledged=source.get('subscription_acknowledged'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=int, choices=(180, 360), default=360)
    args = parser.parse_args()
    root = Path('/srv/ai-server/trading')
    member = bounded_load(root/MEMBERSHIP)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    report = root/'research_lab/reports'/('successor_close_rollover_'+stamp+'.json')
    evidence = dict(status='RUNNING', exchange_requests=0, financial_writes=0,
                    original_deadline_ms=15000, samples=[])
    start = time.monotonic()

    def publish():
        pending = report.with_name(report.name+'.pending')
        pending.write_text(json.dumps(evidence, indent=2))
        pending.replace(report)

    print(json.dumps(dict(report=str(report))), flush=True)
    while time.monotonic()-start < args.seconds:
        try:
            source = bounded_load(root/SOURCE)
            row = close_evidence(member, source, int(time.time()*1000))
        except Exception as exc:
            row = dict(at_ms=int(time.time()*1000), error_type=type(exc).__name__)
        evidence['samples'].append(row)
        publish()
        phase = int(time.time()*1000) % 300000
        time.sleep(min(.5 if phase < 20000 else 5,
                       max(0, args.seconds-(time.monotonic()-start))))
    evidence['status'] = 'COMPLETED'
    publish()
    print(json.dumps(dict(report=str(report), status='COMPLETED',
                          samples=len(evidence['samples']))), flush=True)


if __name__ == '__main__':
    main()
