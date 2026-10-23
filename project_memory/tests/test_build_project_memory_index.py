from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from project_memory.scripts.build_project_memory_index import (
    init_db,
    prune_stale_source_chunks,
)


class BuildProjectMemoryIndexTest(unittest.TestCase):
    def test_prunes_only_tail_chunks_for_changed_source(self):
        with tempfile.TemporaryDirectory() as temporary:
            con = init_db(Path(temporary) / "memory.sqlite")
            for source, index in (("a.md", 0), ("a.md", 1), ("a.md", 2), ("b.md", 9)):
                con.execute(
                    """
                    insert into chunks(
                      source_path, chunk_index, source_mtime, source_size,
                      content_hash, text, embedding, dim, updated_at
                    ) values(?,?,?,?,?,?,?,?,?)
                    """,
                    (source, index, 1.0, 1, f"h-{source}-{index}", "x", b"1234", 1, "now"),
                )
            con.commit()
            removed = prune_stale_source_chunks(con, "a.md", 1)
            self.assertEqual(removed, 2)
            self.assertEqual(
                con.execute(
                    "select source_path, chunk_index from chunks order by source_path, chunk_index"
                ).fetchall(),
                [("a.md", 0), ("b.md", 9)],
            )
            con.close()

    def test_rejects_negative_chunk_count(self):
        with tempfile.TemporaryDirectory() as temporary:
            con = sqlite3.connect(Path(temporary) / "memory.sqlite")
            with self.assertRaisesRegex(ValueError, "current_chunk_count"):
                prune_stale_source_chunks(con, "a.md", -1)
            con.close()


if __name__ == "__main__":
    unittest.main()
