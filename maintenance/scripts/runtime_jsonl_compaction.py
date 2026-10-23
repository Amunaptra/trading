#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path('/srv/ai-server/trading')
MAINT = ROOT / 'maintenance'
REPORT = MAINT / 'reports' / 'runtime_jsonl_compaction_report.json'
PARTITION_REPORT = MAINT / 'reports' / 'latest_jsonl_partition_mirror.json'
STATE_DIR = MAINT / 'state' / 'jsonl_partition_offsets'
BACKUP_ROOT = ROOT / 'backups' / 'runtime_jsonl_compaction'

SOURCES = [
    ROOT / 'signal_layer/data/decisions.jsonl',
    ROOT / 'signal_layer/data/trade_plans.jsonl',
    ROOT / 'signal_layer/data/tradeable_plans.jsonl',
    ROOT / 'signal_layer/data/signals.jsonl',
    ROOT / 'signal_layer/data/shadow_only_plans.jsonl',
    ROOT / 'signal_layer/data/shadow_events.jsonl',
    ROOT / 'signal_layer/data/closed_positions_history.jsonl',
    ROOT / 'signal_layer/data/experimental_closed_positions_history.jsonl',
    ROOT / 'signal_layer/data/experimental_relaxed_tp1_shadow_closed_positions_history.jsonl',
    ROOT / 'execution_layer_v4/runtime/order_intents.jsonl',
    ROOT / 'execution_layer_v4/runtime/execution_decision_events.jsonl',
    ROOT / 'execution_layer_v4/runtime/tradeable_plan_disposition_events.jsonl',
    ROOT / 'execution_layer_v4/runtime/execution_quality_events.jsonl',
    ROOT / 'execution_layer_v4/runtime/chain_telemetry.jsonl',
    ROOT / 'execution_layer_v4/runtime/profit_lock_events.jsonl',
    ROOT / 'execution_layer_v4/runtime/position_margin_events.jsonl',
    ROOT / 'execution_layer_v4/runtime/symbol_settings_events.jsonl',
    ROOT / 'execution_layer_v4/runtime/exchange_write_events.jsonl',
    ROOT / 'execution_layer_v4/runtime/shadow_v4_mirror_events.jsonl',
    ROOT / 'execution_layer_v4/runtime/order_submit_failures.jsonl',
    ROOT / 'execution_layer_v4/runtime/partial_exits.jsonl',
]

DEFAULT_MIN_SIZE = 64 * 1024 * 1024
DEFAULT_KEEP_DAYS = 2
DEFAULT_TAIL_LINES = 5000
DEFAULT_BACKUP_RETENTION_DAYS = 7


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return default


def atomic_write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str) + '\n', encoding='utf-8')
    tmp.replace(path)


def source_name(path: Path) -> str:
    rel = path.relative_to(ROOT)
    return '__'.join(rel.with_suffix('').parts)


def state_path(path: Path) -> Path:
    return STATE_DIR / f'{source_name(path)}.json'


def parse_dt(value: Any) -> datetime | None:
    if value in (None, ''):
        return None
    try:
        if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit()):
            n = int(value)
            if n > 10_000_000_000:
                return datetime.fromtimestamp(n / 1000, timezone.utc)
            return datetime.fromtimestamp(n, timezone.utc)
        dt = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def row_dt(row: dict[str, Any]) -> datetime | None:
    candidates = [
        row.get('updated_at'), row.get('created_at'), row.get('event_at'), row.get('time'),
        row.get('closed_at'), row.get('opened_at'), row.get('timestamp'), row.get('ts'),
        row.get('run_started_at'), row.get('signal_source_updated_at'),
    ]
    features = row.get('features') if isinstance(row.get('features'), dict) else {}
    candidates.extend([features.get('open_time'), features.get('close_time'), row.get('open_time'), row.get('close_time')])
    for value in candidates:
        dt = parse_dt(value)
        if dt:
            return dt
    return None


def partition_caught_up(path: Path, partition_report: dict[str, Any]) -> tuple[bool, str]:
    rows = partition_report.get('rows') or []
    source = str(path)
    for row in rows:
        if row.get('source') == source:
            if not row.get('exists'):
                return False, 'source_missing_in_partition_report'
            if row.get('status') not in {'caught_up', 'snapshot_rewritten'}:
                return False, f"partition_status_{row.get('status')}"
            size = path.stat().st_size if path.exists() else 0
            offset = int(row.get('offset_after') or 0)
            # Allow a small append delta; the script is run after a fresh mirror in the normal check path.
            if row.get('mirror_type') != 'snapshot_rewrite' and abs(size - offset) > 2 * 1024 * 1024:
                return False, f'partition_offset_lag_bytes_{size - offset}'
            return True, 'partition_caught_up'
    return False, 'not_in_partition_report'


def compact_file(path: Path, cutoff: datetime, tail_lines: int, min_size: int, apply: bool, backup_dir: Path) -> dict[str, Any]:
    if not path.exists():
        return {'source': str(path), 'exists': False, 'status': 'missing'}
    stat = path.stat()
    if stat.st_size < min_size:
        return {'source': str(path), 'exists': True, 'status': 'skipped_below_min_size', 'size_before': stat.st_size}

    started = time.time()
    retained: list[bytes] = []
    kept_by_date = 0
    kept_tail_only = 0
    total = 0
    bad = 0
    tmp = path.with_suffix(path.suffix + f'.compact_tmp_{os.getpid()}')

    with path.open('rb') as src, tmp.open('wb') as out:
        for line in src:
            if not line.strip():
                continue
            total += 1
            keep = False
            try:
                row = json.loads(line)
                if isinstance(row, dict):
                    dt = row_dt(row)
                    keep = bool(dt and dt >= cutoff)
            except Exception:
                bad += 1
            if keep:
                out.write(line if line.endswith(b'\n') else line + b'\n')
                kept_by_date += 1
            else:
                retained.append(line if line.endswith(b'\n') else line + b'\n')
                if len(retained) > tail_lines:
                    retained.pop(0)
        # If the date parser could not retain enough, keep a small tail safety window.
        if kept_by_date == 0 and retained:
            for line in retained:
                out.write(line)
                kept_tail_only += 1

    size_after = tmp.stat().st_size
    result = {
        'source': str(path),
        'exists': True,
        'status': 'would_compact' if not apply else 'compacted',
        'size_before': stat.st_size,
        'size_after': size_after,
        'bytes_reduced': max(stat.st_size - size_after, 0),
        'rows_seen': total,
        'rows_kept_by_date': kept_by_date,
        'rows_kept_tail_only': kept_tail_only,
        'bad_rows': bad,
        'cutoff': cutoff.isoformat(),
        'elapsed_seconds': round(time.time() - started, 3),
    }
    if not apply:
        tmp.unlink(missing_ok=True)
        return result

    backup_dir.mkdir(parents=True, exist_ok=True)
    backup = backup_dir / (path.name + '.precompact')
    shutil.move(str(path), str(backup))
    shutil.move(str(tmp), str(path))
    os.chmod(path, stat.st_mode & 0o777)

    new_stat = path.stat()
    atomic_write(state_path(path), {
        'updated_at': utc_now(),
        'source': str(path),
        'inode': new_stat.st_ino,
        'size_bytes': new_stat.st_size,
        'offset': new_stat.st_size,
        'caught_up': True,
        'set_by': 'runtime_jsonl_compaction',
        'backup': str(backup),
    })
    result['backup'] = str(backup)
    return result


def systemctl_user(args: list[str]) -> dict[str, Any]:
    proc = subprocess.run(['systemctl', '--user', *args], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return {'cmd': ['systemctl', '--user', *args], 'returncode': proc.returncode, 'stdout': proc.stdout[-2000:], 'stderr': proc.stderr[-2000:]}


def prune_old_backups(retention_days: int) -> list[dict[str, Any]]:
    if retention_days <= 0 or not BACKUP_ROOT.exists():
        return []
    cutoff = time.time() - (retention_days * 86400)
    actions: list[dict[str, Any]] = []
    for path in sorted(BACKUP_ROOT.iterdir()):
        if not path.is_dir():
            continue
        try:
            if path.stat().st_mtime >= cutoff:
                continue
            size = sum(item.stat().st_size for item in path.rglob('*') if item.is_file())
            shutil.rmtree(path)
            actions.append({'path': str(path), 'status': 'removed', 'bytes_removed': size})
        except Exception as exc:
            actions.append({'path': str(path), 'status': 'remove_failed', 'error': str(exc)})
    return actions


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--apply', action='store_true')
    ap.add_argument('--keep-days', type=int, default=DEFAULT_KEEP_DAYS)
    ap.add_argument('--tail-lines', type=int, default=DEFAULT_TAIL_LINES)
    ap.add_argument('--min-size-mb', type=int, default=64)
    ap.add_argument('--pause-signal-timer', action='store_true')
    ap.add_argument('--pause-partition-timer', action='store_true')
    ap.add_argument('--backup-retention-days', type=int, default=DEFAULT_BACKUP_RETENTION_DAYS)
    args = ap.parse_args()

    partition_report = read_json(PARTITION_REPORT, {})
    cutoff = datetime.now(timezone.utc) - timedelta(days=args.keep_days)
    min_size = args.min_size_mb * 1024 * 1024
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')
    backup_dir = BACKUP_ROOT / stamp

    service_actions: list[dict[str, Any]] = []
    if args.apply and args.pause_signal_timer:
        service_actions.append(systemctl_user(['stop', 'signal-layer-cycle.timer']))
    if args.apply and (args.pause_signal_timer or args.pause_partition_timer):
        service_actions.append(systemctl_user(['stop', 'trading-jsonl-partition-mirror.timer']))

    results = []
    try:
        for path in SOURCES:
            if not path.exists():
                results.append({'source': str(path), 'exists': False, 'status': 'missing'})
                continue
            ok, reason = partition_caught_up(path, partition_report)
            if not ok:
                results.append({'source': str(path), 'exists': True, 'status': 'skipped_partition_not_verified', 'reason': reason, 'size_before': path.stat().st_size})
                continue
            results.append(compact_file(path, cutoff, args.tail_lines, min_size, args.apply, backup_dir))
    finally:
        if args.apply and (args.pause_signal_timer or args.pause_partition_timer):
            service_actions.append(systemctl_user(['start', 'trading-jsonl-partition-mirror.timer']))
        if args.apply and args.pause_signal_timer:
            service_actions.append(systemctl_user(['start', 'signal-layer-cycle.timer']))

    prune_actions = prune_old_backups(args.backup_retention_days) if args.apply else []

    payload = {
        'updated_at': utc_now(),
        'schema_version': 'runtime_jsonl_compaction_v1',
        'mode': 'apply' if args.apply else 'dry_run',
        'keep_days': args.keep_days,
        'tail_lines': args.tail_lines,
        'min_size_mb': args.min_size_mb,
        'partition_report': str(PARTITION_REPORT),
        'backup_dir': str(backup_dir) if args.apply else None,
        'backup_retention_days': args.backup_retention_days,
        'service_actions': service_actions,
        'backup_prune_actions': prune_actions,
        'results': results,
        'summary': {
            'total': len(results),
            'compacted_or_would': sum(1 for r in results if r.get('status') in {'compacted', 'would_compact'}),
            'skipped': sum(1 for r in results if str(r.get('status', '')).startswith('skipped')),
            'bytes_reduced': sum(int(r.get('bytes_reduced') or 0) for r in results),
        },
        'safety': [
            'Only sources present and caught up in latest_jsonl_partition_mirror are eligible.',
            'Partition offset state is moved to the new compacted inode/size after apply to avoid remirroring retained rows.',
            'Original files are moved to timestamped backup directory on apply.',
        ],
    }
    atomic_write(REPORT, payload)
    print(json.dumps({'ok': True, 'report': str(REPORT), 'summary': payload['summary']}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
