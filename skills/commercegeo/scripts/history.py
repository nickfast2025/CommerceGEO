"""List merchant observations or export one saved report as JSON, offline."""

import argparse
from contextlib import closing, contextmanager
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile


_APP_ID = b"CGO1"  # CommerceGEO observation history v1
_SCHEMA = """CREATE TABLE observations (
    id INTEGER PRIMARY KEY, observed_at TEXT NOT NULL, source TEXT NOT NULL,
    currency TEXT, verdict TEXT NOT NULL, digest BLOB NOT NULL UNIQUE, result TEXT NOT NULL
)"""
_INSERT = """INSERT INTO observations (observed_at, source, currency, verdict, digest, result)
             VALUES (?, ?, ?, ?, ?, ?)"""


def validate_time(value: str) -> datetime:
    """Require an explicit observation time and UTC offset, never the host timezone."""
    stamp = r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:?[0-5]\d)"
    if isinstance(value, str) and re.fullmatch(stamp, value, re.ASCII):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            pass
    raise ValueError("observed_at 需要带时区的采集时间，例如 2026-12-27T13:15:00+08:00。")


@contextmanager
def _database(path, mode):
    if mode != "rwc":
        # Even a read-only SQLite connection can create sidecars for a WAL database.
        # Check the header's journal format and application ID before opening it.
        with path.open("rb") as file:
            header = file.read(72)
        if header[18:20] != b"\x01\x01" or header[68:72] != _APP_ID:
            raise ValueError("请选择 CommerceGEO 采集历史文件。")
    uri = path.absolute().as_uri() + "?mode=" + mode
    try:
        with closing(sqlite3.connect(uri, uri=True)) as db, db:
            if mode == "rwc":  # Only for a new file in a private staging directory.
                db.execute(f"PRAGMA application_id = {int.from_bytes(_APP_ID, 'big')}")
                db.execute(_SCHEMA)
            else:
                schema = db.execute("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL")
                if schema.fetchall() != [(_SCHEMA,)]:
                    raise ValueError("采集历史文件结构不匹配。")
            yield db
    except sqlite3.Error as exc:
        raise ValueError(f"无法访问 CommerceGEO 采集历史文件：{exc}") from exc


def record(path: Path, result: dict) -> int:
    """Append an explicitly dated merchant check. Replays reuse its original ID."""
    validate_time(result.get("observed_at"))
    source = result.get("source")
    if not isinstance(source, str) or not source.strip():
        raise ValueError("保存历史需要填写采集来源 source。")
    if (not all(isinstance(result.get(k), dict) for k in ("payload", "report"))
            or not isinstance(result.get("verdict"), str)):
        raise ValueError("保存历史需要完整的检查资料和报告。")
    body = json.dumps(result, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    digest = hashlib.sha256(body.encode()).digest()
    row = (result["observed_at"], source, result.get("currency"), result["verdict"], digest, body)
    if not path.exists():
        # Publish the first complete observation atomically, never replacing an existing file.
        with tempfile.TemporaryDirectory(dir=path.parent) as directory:
            staged = Path(directory) / "history.sqlite"
            with _database(staged, "rwc") as db:
                first = db.execute(_INSERT, row).lastrowid
            try:
                os.link(staged, path)
                return first
            except FileExistsError:
                pass  # A concurrent writer may have initialized the file.
    with _database(path, "rw") as db:
        db.execute(_INSERT + " ON CONFLICT(digest) DO NOTHING", row)
        return db.execute("SELECT id FROM observations WHERE digest = ?", (digest,)).fetchone()[0]


def read(path: Path, observation_id=None):
    """List summaries in insertion order, or return the original merchant result."""
    with _database(path, "ro") as db:
        if observation_id is None:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute(
                "SELECT id, observed_at, source, currency, verdict FROM observations ORDER BY id")]
        row = db.execute("SELECT result FROM observations WHERE id = ?", (observation_id,)).fetchone()
        if row is None:
            raise ValueError(f"没有编号为 {observation_id} 的采集记录。")
        return json.loads(row[0])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("history", type=Path, help="Existing CommerceGEO history database")
    cli.add_argument("--id", type=int, help="Export the full report for this observation ID")
    args = cli.parse_args()
    try:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps(read(args.history, args.id), ensure_ascii=False, allow_nan=False, indent=2))
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
