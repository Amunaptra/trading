"""Publish only this startup incident section, preserving concurrent live docs."""
from pathlib import Path
from tools import publish_successor_quote_docs as publisher

publisher.STAGE = Path('/tmp/successor_startup_docs')
publisher.FILES = ('CHANGELOG_AFTER_FULL_BACKUP.md', 'docs/ops/CURRENT_PROJECT_HANDOFF.md',
    'docs/arch/cpc_successor_v1/SUCCESSOR_FEED_STARTUP_20261005.md')

if __name__ == '__main__':
    publisher.main()
