"""Publish cold review and merge only its new operational sections."""
from pathlib import Path
import shutil
import sys
sys.path.insert(0, '/mnt/SlotEng/Project/trading')
from tools import publish_successor_full_docs as publisher

stage = Path('/tmp/successor_fresh14_docs_20261017')
name = 'successor_fresh14_review_20261017.md'
target = publisher.ROOT / 'research_lab/reports' / name
if target.exists():
    raise RuntimeError('review_already_exists')
publisher.STAGE = stage
sys.argv = ['publish', '--ops-only']
publisher.main()
shutil.copy2(stage / name, target)
print('review_sha256=' + publisher.sha(target))
