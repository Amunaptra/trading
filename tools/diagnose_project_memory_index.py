from __future__ import annotations

import sqlite3
from pathlib import Path


ROOT = Path("/srv/ai-server/trading")
DB = ROOT / "data_lake/project_memory/project_memory.sqlite"


def main() -> None:
    connection = sqlite3.connect(DB)
    tables = connection.execute(
        "SELECT name, sql FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    print("TABLES")
    for name, sql in tables:
        print(name, sql)
    print("ADR_ROWS")
    for table_name, sql in tables:
        columns = [row[1] for row in connection.execute(f"PRAGMA table_info({table_name})")]
        if "source_path" not in columns:
            continue
        rows = connection.execute(
            f"SELECT source_path, COUNT(*) FROM {table_name} "
            "WHERE source_path LIKE ? OR source_path LIKE ? GROUP BY source_path",
            ("%ADR-04%", "%PILOT_FILL_LIFECYCLE_AND_NOMIC_PATH_FILTER_FIXED%"),
        ).fetchall()
        print(table_name, rows)
    connection.close()


if __name__ == "__main__":
    main()
