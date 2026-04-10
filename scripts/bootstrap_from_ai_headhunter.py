import argparse
import os
import sqlite3
import sys
from pathlib import Path


TABLES = ["companies", "candidates", "educations", "work_experiences"]
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def ensure_target_schema(target_db: Path) -> None:
    os.environ["DATABASE_URL"] = f"sqlite:///{target_db.as_posix()}"
    from app.core.database import init_db

    init_db()


def copy_table(target_conn: sqlite3.Connection, table: str) -> int:
    src_cols = [row[1] for row in target_conn.execute(f"PRAGMA source_db.table_info({table})").fetchall()]
    dst_cols = [row[1] for row in target_conn.execute(f"PRAGMA table_info({table})").fetchall()]
    common_cols = [col for col in src_cols if col in dst_cols]
    if not common_cols:
        return 0

    cols_sql = ", ".join(common_cols)
    target_conn.execute(f"DELETE FROM {table}")
    target_conn.execute(
        f"INSERT OR REPLACE INTO {table} ({cols_sql}) SELECT {cols_sql} FROM source_db.{table}"
    )
    return target_conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def main() -> None:
    parser = argparse.ArgumentParser(description="把 ai_headhunter 现有数据复制到独立 itjuzi 数据库")
    parser.add_argument(
        "--source-db",
        default=r"C:\Users\test\my_project\ai-headhunter\backend\data\headhunter.db",
    )
    parser.add_argument(
        "--target-db",
        default=r"C:\Users\test\my_project\itjuzi-data-service\data\itjuzi_data.db",
    )
    args = parser.parse_args()

    source_db = Path(args.source_db)
    target_db = Path(args.target_db)
    target_db.parent.mkdir(parents=True, exist_ok=True)

    ensure_target_schema(target_db)

    conn = sqlite3.connect(str(target_db))
    try:
        conn.execute("ATTACH DATABASE ? AS source_db", (str(source_db),))
        result = {}
        for table in TABLES:
            result[table] = copy_table(conn, table)
        conn.commit()
    finally:
        conn.close()

    print("bootstrap_done")
    for table, count in result.items():
        print(f"{table}={count}")


if __name__ == "__main__":
    main()
