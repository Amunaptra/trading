"""Publish scoped exit-price repair handoff; preserve unrelated live sections."""
from pathlib import Path
from tools import publish_successor_full_docs as publish

publish.STAGE=Path('/tmp/successor_tp_docs')
publish.FILES=('CHANGELOG_AFTER_FULL_BACKUP.md','docs/ops/CURRENT_PROJECT_HANDOFF.md',
    'docs/arch/cpc_successor_v1/SUCCESSOR_TP_EXECUTION_20261006.md')

if __name__=='__main__':publish.main()
