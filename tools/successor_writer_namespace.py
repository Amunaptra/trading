"""Read-only precondition for financial maintenance in the actual writer namespace.

The production V4 flock is /tmp-local. A lock acquired in sync or on the host
does not exclude the manager. This check precedes any maintenance mutation;
it never replaces the existing write lock or touches the production singleton.
"""
import os
from pathlib import Path

ROOT = Path('/srv/ai-server/trading')


def singleton_owner(lines, identity):
    owners = []
    for line in lines.splitlines():
        fields = line.split()
        if len(fields) != 8 or fields[1:4] != ['FLOCK', 'ADVISORY', 'WRITE']:
            continue
        try:
            major, minor, inode = fields[5].split(':')
            key = int(major, 16), int(minor, 16), int(inode)
            pid = int(fields[4])
        except ValueError:
            continue
        if key == identity and pid > 0:
            owners.append(pid)
    if len(owners) != 1:
        raise ValueError('exact_singleton_flock_owner_required')
    return owners[0]


def require_manager_namespace():
    """Return canonical singleton PID, or fail before any API/config/write lock."""
    try:
        stat = Path('/tmp/successor-v4-consumer-v2.lock').stat()
        identity = os.major(stat.st_dev), os.minor(stat.st_dev), stat.st_ino
        owner = singleton_owner(Path('/proc/locks').read_text(), identity)
        with Path(f'/proc/{owner}/cmdline').open('rb') as stream:
            raw = stream.read(4097)
        expected = ['python3', '-m', 'execution_layer_v4.successor_demo_consumer_v2',
                    '--root', str(ROOT)]
        if len(raw) > 4096 or raw.decode().rstrip('\0').split('\0') != expected:
            raise ValueError('canonical_singleton_command_required')
        if os.readlink('/proc/self/ns/mnt') != os.readlink(f'/proc/{owner}/ns/mnt'):
            raise ValueError('actual_writer_mount_namespace_required')
    except (OSError, ValueError, UnicodeError, AttributeError):
        raise ValueError('run_financial_maintenance_inside_actual_v4_manager_namespace') from None
    return owner
