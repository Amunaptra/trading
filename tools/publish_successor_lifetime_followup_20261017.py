"""Append new natural-fill evidence without rewriting prior observations."""
import importlib.util
import json
from pathlib import Path

base = Path('/tmp/successor_quote_lifetime_docs_20261017')
spec = importlib.util.spec_from_file_location('publication', base/'pack/code/publish_successor_quote_lifetime_docs_20261017.py')
pub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pub)
pub.guards()
files = {
    'first_natural_fill_protection.json': pub.PACK/'first_natural_fill_protection.json',
    'successor_quote_lifetime_first_natural_fill_20261017.md': pub.ROOT/'research_lab/reports/successor_quote_lifetime_first_natural_fill_20261017.md',
    'verify_successor_lifetime_first_fill_20261017.py': pub.PACK/'code/verify_successor_lifetime_first_fill_20261017.py',
}
proof = {str(dest): pub.immutable_copy(base/name, dest) for name, dest in files.items()}
pub.guards()
print(json.dumps(proof, sort_keys=True))
