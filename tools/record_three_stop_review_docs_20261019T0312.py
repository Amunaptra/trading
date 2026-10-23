"""Persist audit documentation only; never production code or configuration."""
from pathlib import Path
import hashlib
import json

def main():
    root = Path('/mnt/SlotEng/Project/trading')
    stage = Path('/tmp/successor_three_stops_20261019T0312')
    name = 'successor_three_stops_review_20261019T0312.md'
    report = (stage / name).read_bytes()
    target = root / 'research_lab/reports' / name
    assert not target.exists()
    handoff = root / 'docs/ops/CURRENT_PROJECT_HANDOFF.md'
    old = handoff.read_bytes()
    local = (stage / 'local_handoff.md').read_text(encoding='utf-8')
    section = local.split('## 2026-10-19 03:12 UTC', 1)[1].split('\n## ', 1)[0]
    note = '## 2026-10-19 03:12 UTC' + section
    assert b'## 2026-10-19 03:12 UTC' not in old
    with (stage / 'nas_handoff_before.md').open('xb') as f:
        f.write(old)
    with target.open('xb') as f:
        f.write(report)
    header, rest = old.split(b'\n', 1)
    handoff.write_bytes(header + b'\n\n' + note.encode('utf-8') + b'\n' + rest)
    receipt = dict(documentation_only=True, report_sha256=hashlib.sha256(report).hexdigest(),
                   handoff_before_sha256=hashlib.sha256(old).hexdigest(),
                   handoff_after_sha256=hashlib.sha256(handoff.read_bytes()).hexdigest(),
                   backup=str(stage / 'nas_handoff_before.md'), production_code_changes=0,
                   exchange_requests=0, runtime_changes=0)
    with (stage / 'documentation_receipt.json').open('x') as f:
        json.dump(receipt, f, indent=2)
    print(json.dumps(receipt))

if __name__ == '__main__':
    main()
