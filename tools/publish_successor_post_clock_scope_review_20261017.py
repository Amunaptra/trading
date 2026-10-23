"""Immutable cold packet and merge-only operation notes; no runtime writes."""
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path

ROOT = Path('/mnt/SlotEng/Project/trading')
STAGE = Path('/tmp/successor_ui_scopes_20261017')


def main():
    spec = importlib.util.spec_from_file_location('guard', '/tmp/successor_quote_lifetime_docs_20261017/pack/code/publish_successor_quote_lifetime_docs_20261017.py')
    guard = importlib.util.module_from_spec(spec); spec.loader.exec_module(guard); guard.guards()
    installed = json.loads((STAGE / 'installed.json').read_text())
    backup = Path(installed['backup'])
    live = json.loads((backup / 'live_http.json').read_text())
    assert live['financial_guards_unchanged'] is True
    receipt = backup / 'documentation_publication.json'
    assert not receipt.exists(), 'publication_already_recorded'
    packet = ROOT / 'data_lake/research/successor_post_clock_epoch_20261017_v1'
    mapping = {p: packet / p.name for p in (STAGE / 'data_lake/research/successor_post_clock_epoch_20261017_v1').glob('*.json')}
    for name in ('staged_verification.json', 'installed.json'):
        mapping[STAGE / name] = packet / name
    mapping[backup / 'live_http.json'] = packet / 'live_http.json'
    for path in (STAGE / 'execution_layer_v4').rglob('*'):
        if path.is_file(): mapping[path] = packet / path.relative_to(STAGE)
    for path in (STAGE / 'tools').glob('*'):
        if path.is_file(): mapping[path] = packet / 'code' / path.name
    for name in ('verify_successor_ui_stage_20261017.py', 'deploy_successor_ui_scopes_20261017.py',
                 'verify_successor_ui_live_20261017.py', 'publish_successor_post_clock_scope_review_20261017.py'):
        subdir = ('code/rollout_v1' if name in ('verify_successor_ui_stage_20261017.py', 'deploy_successor_ui_scopes_20261017.py')
                  else 'code/publication_v2' if name == 'publish_successor_post_clock_scope_review_20261017.py' else 'code')
        mapping[STAGE / name] = packet / subdir / name
    first_backup = ROOT / 'backups/successor_ui_scopes_20261017T191700Z'
    for name in ('installed.json', 'live_http.json'):
        mapping[first_backup / name] = packet / 'rollout_v1' / name
    report = 'research_lab/reports/successor_post_clock_epoch_scope_review_20261017.md'
    mapping[STAGE / 'report.md'] = ROOT / report
    files = {str(dest.relative_to(ROOT)): guard.immutable_copy(source, dest) for source, dest in mapping.items()}
    section = '''## 2026-10-17 — Single-leg scope, complete post-clock cash and UI scopes

Read research_lab/reports/successor_post_clock_epoch_scope_review_20261017.md.
User retained single-leg perpetual architecture; no spot/dated-futures expansion.
Frozen eight post-final-clock owners CLOSED: gross+0.27712000, fees0.77565764,
net-0.49853764 excluding funding. Clean seven net-2.88301043; excluded DUSK winner
net+2.38447279 retains ReadTimeout incident. All four stops sampled peak<0.465R
(not full tick MFE). Clock repair is NOT established economic cure.
Frozen620 source closes net-76.07814891 vs586 clean net-86.29000144, excluded34
net+10.21185253. No eligibility/financial rewrite. UI labels clean net separately,
shows source cash and bounded excluded view. Frontend shared in-flight snapshot
and8s abort prevent new overlapping poll accumulation; old browser must reload.
28local/28NAS final regressions, full frozen cash parity, local JS behavior/syntax PASS.
First3UI files then onlybackend read-only socket deadline deployed; exact Gunicorn
HUP only, no container/App/Collector restart. First backup successor_ui_scopes_20261017T191700Z;
final backup and HTTP proof in cold packet/installed.json and live_http.json.
Financial code/settings/activation/evaluation policy preserved. Root economic
remedy objective OPEN; do not promote a profitable strategy based on this work.'''
    section += '\nLive HTTP verification: ' + ('PASS.' if live.get('http_passed') else 'NOT PASSED; health/backlog issue remains, see receipt error.')
    for name in ('docs/ops/CURRENT_PROJECT_HANDOFF.md', 'CHANGELOG_AFTER_FULL_BACKUP.md'):
        dest = ROOT / name
        before = dest.read_bytes(); text = before.decode('utf-8-sig')
        if section.splitlines()[0] in text: raise ValueError('section_already_exists:' + name)
        guard.immutable_copy(dest, backup / 'docs_before' / name)
        head, tail = text.split('\n', 1)
        pending = dest.with_name(dest.name + '.post-clock-scope-doc-stage')
        pending.write_text(head + '\n\n' + section + '\n\n' + tail.lstrip('\r\n'), encoding='utf-8')
        assert dest.read_bytes() == before, 'concurrent_document_edit'
        pending.replace(dest); files[name] = guard.sha(dest)
    guard.guards()
    with receipt.open('x') as stream:
        json.dump(dict(at=datetime.now(timezone.utc).isoformat(), files=files,
                       financial_runtime_unchanged=True, http_passed=live.get('http_passed')), stream, indent=2)
    print(json.dumps(dict(published_files=len(files), report=report, backup=str(backup), http_passed=live.get('http_passed'))))


if __name__ == '__main__':
    main()
