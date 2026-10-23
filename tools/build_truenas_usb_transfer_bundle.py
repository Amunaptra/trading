from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


SCHEMA_VERSION = "TrueNASTradingUSBTransferBundleV1"
EXCLUDES = (
    "trading/project_memory",
    "trading/data_lake/project_memory",
    "trading/research_lab/rooms/llm_signal_trader_lab",
)
MOVE_SYSTEM_UNITS = (
    "crypto-ws-collector.service",
    "crypto-liquidation-collector.service",
    "ws-collector-watchdog.service",
    "ws-collector-watchdog.timer",
)
MOVE_USER_PREFIXES = (
    "alpha-basis-forward-capture",
    "execution-layer-v4-",
    "trading-maintenance-logrotate",
)
STAY_USER_PREFIXES = (
    "project-memory-index",
    "forge",
    "llm-signal-trader-lab",
)


class BundleError(RuntimeError):
    pass


def run_text(command: list[str], *, check: bool = True) -> str:
    completed = subprocess.run(command, check=check, text=True, capture_output=True)
    return completed.stdout


def atomic_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".partial", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_record(path: Path, root: Path) -> dict[str, Any]:
    return {
        "path": path.relative_to(root).as_posix(),
        "bytes": path.stat().st_size,
        "mode": oct(path.stat().st_mode & 0o7777),
        "sha256": sha256_file(path),
    }


def snapshot_command(path: Path, command: list[str]) -> None:
    completed = subprocess.run(command, text=True, capture_output=True)
    payload = {
        "command": command,
        "returncode": completed.returncode,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
    }
    atomic_write(path, (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode())


def copy_service_inventory(bundle_dir: Path) -> dict[str, Any]:
    inventory = bundle_dir / "service_inventory"
    inventory.mkdir()
    user_source = Path("/home/ollama/.config/systemd/user")
    user_target = inventory / "user_units_all_reference"
    if user_source.is_dir():
        shutil.copytree(user_source, user_target, symlinks=True, copy_function=shutil.copy2)

    system_target = inventory / "system_units_move"
    system_target.mkdir()
    copied_system: list[str] = []
    for unit in MOVE_SYSTEM_UNITS:
        source = Path("/etc/systemd/system") / unit
        if source.is_file():
            shutil.copy2(source, system_target / unit)
            copied_system.append(unit)
        dropin = source.with_name(source.name + ".d")
        if dropin.is_dir():
            shutil.copytree(dropin, system_target / dropin.name, symlinks=True, copy_function=shutil.copy2)
    watchdog = Path("/usr/local/bin/ws_collector_watchdog.sh")
    if watchdog.is_file():
        shutil.copy2(watchdog, inventory / watchdog.name)

    snapshots = inventory / "snapshots"
    snapshots.mkdir()
    snapshot_command(snapshots / "system_unit_files.json", ["systemctl", "list-unit-files", "--no-pager", "--no-legend"])
    snapshot_command(snapshots / "system_units_all.json", ["systemctl", "list-units", "--all", "--no-pager", "--no-legend"])
    snapshot_command(snapshots / "user_unit_files.json", ["systemctl", "--user", "list-unit-files", "--no-pager", "--no-legend"])
    snapshot_command(snapshots / "user_units_all.json", ["systemctl", "--user", "list-units", "--all", "--no-pager", "--no-legend"])
    snapshot_command(snapshots / "processes.json", ["ps", "-eo", "pid,ppid,user,lstart,cmd", "--sort=pid"])
    snapshot_command(snapshots / "listeners.json", ["ss", "-lntup"])
    snapshot_command(snapshots / "mounts.json", ["findmnt", "-J"])
    snapshot_command(snapshots / "python.json", ["python3", "--version"])
    snapshot_command(snapshots / "crontab_ollama.json", ["crontab", "-l"])

    classification = {
        "move_system_units": list(MOVE_SYSTEM_UNITS),
        "copied_system_units": copied_system,
        "move_user_unit_prefixes": list(MOVE_USER_PREFIXES),
        "stay_on_61_user_unit_prefixes": list(STAY_USER_PREFIXES),
        "rule": "Nomic/project-memory and AI services stay on 192.168.8.61; trading services move to TrueNAS",
    }
    atomic_write(
        inventory / "deployment_classification.json",
        (json.dumps(classification, indent=2, sort_keys=True) + "\n").encode(),
    )
    files = sorted(path for path in inventory.rglob("*") if path.is_file())
    return {"classification": classification, "files": [file_record(path, bundle_dir) for path in files]}


def create_archive(source_root: Path, bundle_dir: Path) -> Path:
    source_parent = source_root.parent
    source_name = source_root.name
    partial = bundle_dir / "trading_project_base.tar.zst.partial"
    final = bundle_dir / "trading_project_base.tar.zst"
    if partial.exists() or final.exists():
        raise BundleError("archive_target_already_exists")
    tar_command = [
        "tar",
        "--acls",
        "--xattrs",
        "--numeric-owner",
        "--sparse",
        "--one-file-system",
        "--checkpoint=200000",
        "--checkpoint-action=echo=TRADING_USB_TAR_CHECKPOINT_%u",
    ]
    for exclusion in EXCLUDES:
        tar_command.append(f"--exclude={exclusion}")
    tar_command.extend(["-C", str(source_parent), "-cf", "-", source_name])
    with partial.open("wb") as output:
        tar_process = subprocess.Popen(tar_command, stdout=subprocess.PIPE)
        if tar_process.stdout is None:
            raise BundleError("tar_stdout_unavailable")
        zstd_process = subprocess.Popen(
            ["zstd", "-T0", "-1", "--long=27", "-c"],
            stdin=tar_process.stdout,
            stdout=output,
        )
        tar_process.stdout.close()
        zstd_status = zstd_process.wait()
        tar_status = tar_process.wait()
        output.flush()
        os.fsync(output.fileno())
    if tar_status != 0 or zstd_status != 0:
        raise BundleError(f"archive_pipeline_failed:tar={tar_status}:zstd={zstd_status}")
    os.replace(partial, final)
    return final


def validate_mount(target_mount: Path, expected_device: Path, expected_uuid: str) -> dict[str, Any]:
    target = target_mount.resolve()
    source = run_text(["findmnt", "-n", "-o", "SOURCE", "--target", str(target)]).strip()
    options = run_text(["findmnt", "-n", "-o", "OPTIONS", "--target", str(target)]).strip()
    fstype = run_text(["findmnt", "-n", "-o", "FSTYPE", "--target", str(target)]).strip()
    if Path(source).resolve() != expected_device.resolve():
        raise BundleError(f"unexpected_mount_source:{source}")
    uuid = run_text(["lsblk", "-n", "-o", "UUID", str(expected_device)]).strip()
    if uuid != expected_uuid:
        raise BundleError(f"unexpected_device_uuid:{uuid}")
    if "rw" not in options.split(","):
        raise BundleError("target_mount_not_read_write")
    usage = shutil.disk_usage(target)
    return {
        "device": str(expected_device.resolve()),
        "uuid": uuid,
        "mount": str(target),
        "fstype": fstype,
        "options": options,
        "capacity_bytes": usage.total,
        "free_bytes_before": usage.free,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build a verified trading-to-TrueNAS USB transfer bundle")
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--target-mount", type=Path, required=True)
    parser.add_argument("--expected-device", type=Path, required=True)
    parser.add_argument("--expected-uuid", required=True)
    parser.add_argument("--bundle-name", required=True)
    args = parser.parse_args()

    source_root = args.source_root.resolve()
    if source_root != Path("/srv/ai-server/trading") or not source_root.is_dir():
        raise BundleError("source_root_not_exact_trading_root")
    mount = validate_mount(args.target_mount, args.expected_device, args.expected_uuid)
    bundle_dir = args.target_mount.resolve() / args.bundle_name
    if bundle_dir.exists():
        raise BundleError("bundle_directory_already_exists")
    bundle_dir.mkdir(mode=0o700)
    started = datetime.now(timezone.utc).isoformat()
    try:
        source_bytes = int(run_text(["du", "-sx", "--block-size=1", str(source_root)]).split()[0])
        excluded_sizes: dict[str, int] = {}
        for relative in EXCLUDES:
            path = source_root.parent / relative
            if path.exists():
                excluded_sizes[relative] = int(
                    run_text(["du", "-sx", "--block-size=1", str(path)]).split()[0]
                )
        if mount["free_bytes_before"] < source_bytes + 20 * 1024**3:
            raise BundleError("insufficient_target_capacity")
        service_inventory = copy_service_inventory(bundle_dir)
        pre_manifest = {
            "schema_version": SCHEMA_VERSION,
            "state": "BASE_ARCHIVE_IN_PROGRESS",
            "started_at": started,
            "source_root": str(source_root),
            "source_bytes_before": source_bytes,
            "exclusions": list(EXCLUDES),
            "excluded_sizes": excluded_sizes,
            "mount": mount,
            "service_inventory": service_inventory,
            "cutover_ready": False,
            "requires_final_delta_after_stopping_61_writers": True,
        }
        atomic_write(
            bundle_dir / "manifest.in_progress.json",
            (json.dumps(pre_manifest, indent=2, sort_keys=True) + "\n").encode(),
        )
        archive = create_archive(source_root, bundle_dir)
        archive_sha = sha256_file(archive)
        test = subprocess.run(["zstd", "-t", str(archive)], text=True, capture_output=True)
        if test.returncode != 0:
            raise BundleError(f"zstd_integrity_test_failed:{test.stderr.strip()}")
        source_bytes_after = int(run_text(["du", "-sx", "--block-size=1", str(source_root)]).split()[0])
        final_manifest = {
            **pre_manifest,
            "state": "BASE_ARCHIVE_VERIFIED_REQUIRES_FINAL_DELTA",
            "completed_at": datetime.now(timezone.utc).isoformat(),
            "source_bytes_after": source_bytes_after,
            "source_changed_bytes_during_base_capture": source_bytes_after - source_bytes,
            "archive": {
                "path": archive.name,
                "bytes": archive.stat().st_size,
                "sha256": archive_sha,
                "zstd_integrity_test": "PASS",
                "tar_metadata": ["acls", "xattrs", "numeric_owner", "sparse", "one_file_system"],
            },
            "cutover_ready": False,
            "requires_final_delta_after_stopping_61_writers": True,
        }
        final_manifest["manifest_payload_sha256"] = hashlib.sha256(
            json.dumps(final_manifest, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
        ).hexdigest()
        atomic_write(
            bundle_dir / "manifest.json",
            (json.dumps(final_manifest, indent=2, sort_keys=True) + "\n").encode(),
        )
        atomic_write(
            bundle_dir / "SHA256SUMS",
            f"{archive_sha}  {archive.name}\n".encode(),
        )
        atomic_write(
            bundle_dir / "README_FIRST.txt",
            (
                "This is the verified BASE archive for the TrueNAS trading migration.\n"
                "Do not start trading services from it until the final delta is captured after\n"
                "192.168.8.61 trading writers are stopped. Nomic/project-memory and AI work\n"
                "are intentionally excluded and stay on 192.168.8.61.\n"
            ).encode(),
        )
        atomic_write(bundle_dir / "BASE_ARCHIVE_VERIFIED", b"BASE_ARCHIVE_VERIFIED_REQUIRES_FINAL_DELTA\n")
        os.sync()
        print(json.dumps(final_manifest, indent=2, sort_keys=True))
        return 0
    except Exception as exc:
        failure = {
            "schema_version": SCHEMA_VERSION,
            "state": "FAILED",
            "started_at": started,
            "failed_at": datetime.now(timezone.utc).isoformat(),
            "error": str(exc),
        }
        atomic_write(bundle_dir / "FAILED.json", (json.dumps(failure, indent=2) + "\n").encode())
        raise


if __name__ == "__main__":
    raise SystemExit(main())
