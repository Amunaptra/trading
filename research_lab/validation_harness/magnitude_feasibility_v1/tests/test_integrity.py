from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from research_lab.validation_harness.magnitude_feasibility_v1.integrity import (
    verify_file_map,
    verify_manifest,
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class IntegrityTests(unittest.TestCase):
    def test_file_map_detects_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            artifact = root / "artifact.txt"
            artifact.write_text("sealed", encoding="utf-8")
            expected = _sha(artifact)
            verify_file_map(root, {"artifact.txt": expected}, "test")
            artifact.write_text("drifted", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                verify_file_map(root, {"artifact.txt": expected}, "test")

    def test_manifest_verifies_every_file_and_allowed_root(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            data_root = root / "data"
            data_root.mkdir()
            artifact = data_root / "part.bin"
            artifact.write_bytes(b"payload")
            manifest = {
                "file_count": 1,
                "total_bytes": artifact.stat().st_size,
                "files": [
                    {
                        "path": "data/part.bin",
                        "size": artifact.stat().st_size,
                        "sha256": _sha(artifact),
                    }
                ],
            }
            manifest_path = root / "manifest.json"
            manifest_path.write_text(
                json.dumps(manifest, sort_keys=True), encoding="utf-8"
            )
            verify_manifest(
                root,
                manifest_path,
                _sha(manifest_path),
                allowed_root=data_root,
            )
            artifact.write_bytes(b"changed")
            with self.assertRaises(RuntimeError):
                verify_manifest(
                    root,
                    manifest_path,
                    _sha(manifest_path),
                    allowed_root=data_root,
                )

    def test_manifest_rejects_unlisted_parquet(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            data_root = root / "data"
            data_root.mkdir()
            listed = data_root / "listed.parquet"
            listed.write_bytes(b"listed")
            manifest = {
                "file_count": 1,
                "total_bytes": listed.stat().st_size,
                "files": [
                    {
                        "path": "data/listed.parquet",
                        "size": listed.stat().st_size,
                        "sha256": _sha(listed),
                    }
                ],
            }
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            (data_root / "unlisted.parquet").write_bytes(b"extra")
            with self.assertRaises(RuntimeError):
                verify_manifest(
                    root,
                    manifest_path,
                    _sha(manifest_path),
                    allowed_root=data_root,
                )

    def test_manifest_rejects_path_outside_allowed_root(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            data_root = root / "data"
            data_root.mkdir()
            outside = root / "outside.bin"
            outside.write_bytes(b"x")
            manifest = {
                "file_count": 1,
                "total_bytes": 1,
                "files": [
                    {
                        "path": "outside.bin",
                        "size": 1,
                        "sha256": _sha(outside),
                    }
                ],
            }
            manifest_path = root / "manifest.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            with self.assertRaises(RuntimeError):
                verify_manifest(
                    root,
                    manifest_path,
                    _sha(manifest_path),
                    allowed_root=data_root,
                )


if __name__ == "__main__":
    unittest.main()
