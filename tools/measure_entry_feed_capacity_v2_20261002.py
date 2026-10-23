"""One-shot host-side V2 capacity survey; no HTTP, worker or policy mutation.

Only reads bounded cold audit, bounded hot status and Docker metadata. Writes
one NEW report. Projections are not load tests or expanded-universe evidence.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time

ROOT = Path('/mnt/SlotEng/Project/trading')
NAMES = ('ix-trading-collector-1', 'ix-trading-shared-public-capture-1',
         'ix-trading-v4-manager-1', 'ix-trading-v4-sync-1',
         'ix-trading-successor-capture-1', 'ix-trading-successor-sweep-1',
         'ix-trading-entry-v2-feed-1')


def percentile(values, fraction):
    if not values:
        return None
    values = sorted(values)
    return values[min(len(values)-1, int((len(values)-1)*fraction))]


def distribution(values):
    return dict(count=len(values), p50=percentile(values, .5),
                p95=percentile(values, .95), maximum=max(values) if values else None)


def summarize(raw):
    if len(raw) > 33554432 or not raw.endswith(b'\n'):
        raise ValueError('survey_prefix_bound_or_partial_line')
    rows = []
    previous = None
    for line in raw.splitlines():
        if len(line) > 1000000 or len(rows) >= 20000:
            raise ValueError('survey_row_bound')
        row = json.loads(line)
        claimed = row.pop('record_sha256')
        expected = hashlib.sha256(json.dumps(row, sort_keys=True, separators=(',', ':'),
                                 ensure_ascii=False, allow_nan=False).encode()).hexdigest()
        if claimed != expected or (rows and row['previous_record_sha256'] != previous):
            raise ValueError('survey_prefix_chain_invalid')
        previous = claimed
        row['_bytes'] = len(line)+1
        rows.append(row)
    starts = [i for i, row in enumerate(rows) if row['kind'] == 'PILOT_STARTED']
    if not starts:
        raise ValueError('survey_current_generation_missing')
    rows = rows[starts[-1]:]
    start = rows[0]['recorded_at_ms']
    end = max(row['recorded_at_ms'] for row in rows)
    counts = Counter(row['kind'] for row in rows)
    sizes = defaultdict(list)
    for row in rows:
        sizes[row['kind']].append(row['_bytes'])
    receipt_delays = [r['receipt']['received_at_ms']-r['receipt']['close_time']
                      for r in rows if r['kind'] == 'LIVE_CLOSED_RECEIPT']
    evaluation_delays = [r['evaluated_at_ms']-r['close_time']
                         for r in rows if r['kind'] == 'PATTERN_EVALUATION']
    prep = [r['recorded_at_ms']-r['receipt_cutoff_ms']
            for r in rows if r['kind'] == 'CONTEXT_FROZEN']
    context_groups = defaultdict(list)
    for row in rows:
        if row['kind'] == 'CONTEXT_FROZEN':
            context_groups[row['decision_time']].append(row)
    sweeps = [dict(decision_time=key, contexts=len(group),
                   serial_span_ms=max(r['recorded_at_ms'] for r in group)
                       -min(r['receipt_cutoff_ms'] for r in group))
              for key, group in sorted(context_groups.items())]
    wait_context = sum(x.get('status') == 'WAIT_CONTEXT'
                       for r in rows if r['kind'] == 'PATTERN_EVALUATION'
                       for x in r['results'].values())
    return dict(generation_start_ms=start, last_row_ms=end, duration_ms=end-start,
                rows=len(rows), bytes=sum(r['_bytes'] for r in rows),
                kinds=dict(counts), symbols=len(rows[0]['symbols']),
                bytes_by_kind={k:dict(count=len(v), total=sum(v), mean=sum(v)/len(v))
                               for k, v in sorted(sizes.items())},
                receipt_delay_ms=distribution(receipt_delays),
                evaluation_from_close_ms=distribution(evaluation_delays),
                context_preparation_wall_ms=distribution(prep),
                context_serial_sweeps=sweeps, wait_context_side_results=wait_context,
                last_verified_hash=previous,
                chain_scope='CAPTURED_PREFIX_INTERNAL_LINKS_ONLY_NOT_PREVIOUS_PARTITION')


def inspect():
    result = json.loads(subprocess.check_output(['sudo', 'docker', 'inspect', *NAMES], text=True))
    return {r['Name'].lstrip('/'): dict(started=r['State']['StartedAt'],
               restart=r['RestartCount'], oom=r['State']['OOMKilled'],
               health=r['State'].get('Health', {}).get('Status'),
               memory_limit_bytes=r['HostConfig']['Memory'],
               nano_cpus=r['HostConfig']['NanoCpus']) for r in result}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    output = ROOT / args.output
    if (output.parent != ROOT/'research_lab/reports' or output.exists()
            or not output.name.startswith('cpc_successor_capacity_survey_v2_')):
        raise ValueError('survey_output_scope_or_overwrite')
    before = inspect()
    audit = ROOT/'data_lake/cpc_successor/entry_v2_pilot/date=2026-10-02/events.jsonl'
    size = audit.stat().st_size
    if size > 33554432:
        raise ValueError('survey_audit_prefix_bound')
    with audit.open('rb') as stream:
        raw = stream.read(size)
    raw = raw[:raw.rfind(b'\n')+1]
    summary = summarize(raw)
    status_path = ROOT/'research_lab/runtime/entry_v2_pilot/status.json'
    if status_path.stat().st_size > 1048576:
        raise ValueError('survey_status_bound')
    status = json.loads(status_path.read_text())
    samples = []
    for i in range(3):
        row = json.loads(subprocess.check_output(['sudo', 'docker', 'stats', '--no-stream',
            '--format', '{{json .}}', NAMES[-1]], text=True))
        samples.append(dict(at_ms=time.time_ns()//1000000, cpu_percent=row['CPUPerc'],
                            memory=row['MemUsage'], pids=row['PIDs']))
        if i != 2:
            time.sleep(3)
    code = "from research_lab.alpha_program_v1.shared_public_store import SharedPublicStore; import json; " \
           "s=SharedPublicStore('/srv/ai-server/trading',readonly=True); u=s.state_get('public_universe'); " \
           "print(json.dumps(dict(schema=u['schema_version'],received_at_ms=u['received_at_ms'],symbols=len(u['symbols'])))); s.close()"
    # Existing RO capture container: no API and no printed private configuration.
    universe = json.loads(subprocess.check_output(['sudo', 'docker', 'exec',
                         'ix-trading-successor-capture-1', 'python', '-c', code], text=True))
    mem = {line.split(':')[0]: int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
           if line.split(':')[0] in ('MemTotal', 'MemAvailable', 'SwapTotal', 'SwapFree')}
    projections = []
    for count in (12, 32, 64, 128, universe['symbols']):
        base_daily = summary['bytes']*86400000/max(1, summary['duration_ms'])
        projections.append(dict(symbols=count, cached_5m_bars=count*24,
            audit_bytes_per_day_linear_estimate=round(base_daily*count/summary['symbols']),
            first_to_last_history_launch_seconds_lower_bound=(count-1)*5.1,
            guaranteed_receipt_and_evaluation_audit_burst_rows=count*2,
            current_audit_queue_slots=128,
            caveat='NOT_A_BENCHMARK; SAME_ROW_MIX_LINEAR_ASSUMPTION; excludes network failures/startup latency'))
    after = inspect()
    if before != after:
        raise ValueError('survey_protected_state_changed')
    report = dict(schema_version='CPCSuccessorCapacitySurveyV2',
        generated_at=datetime.now(timezone.utc).isoformat(), authority='NONE',
        exchange_requests=0, exchange_writes=0, services_restarted=0,
        source=dict(path=str(audit.relative_to(ROOT)), captured_bytes=len(raw),
                    sha256=hashlib.sha256(raw).hexdigest()),
        generation=summary, samples=samples, sample_note='THREE_INSTANTANEOUS_SAMPLES_NOT_TIME_AVERAGE',
        host_memory_kib=mem, host_loadavg=Path('/proc/loadavg').read_text().strip(),
        universe=universe, linear_projections=projections,
        status=dict(generated_at_ms=status['generated_at_ms'], health_state=status.get('health_state'),
                    counters=status.get('counters'), admission=status.get('admission'),
                    market_scheduler=status.get('market_scheduler')),
        protected=after)
    with output.open('x') as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write('\n')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
