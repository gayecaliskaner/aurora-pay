"""Reporting helpers: transfer log search and statement archiving."""

import re
import sqlite3
import subprocess
from pathlib import Path

from . import config

_conn = sqlite3.connect(":memory:", check_same_thread=False)
_conn.execute(
    "CREATE TABLE IF NOT EXISTS transfer_log ("
    "id TEXT, owner_name TEXT, from_account TEXT, to_account TEXT, "
    "amount TEXT, created_at TEXT)"
)
_conn.commit()


def reset() -> None:
    """Drop and recreate the in-memory transfer log. Called by store.reset()."""
    _conn.execute("DELETE FROM transfer_log")
    _conn.commit()


def record_transfer(transfer: dict, owner_name: str) -> None:
    _conn.execute(
        "INSERT INTO transfer_log VALUES (?, ?, ?, ?, ?, ?)",
        (
            transfer["id"],
            owner_name,
            transfer["from_account"],
            transfer["to_account"],
            str(transfer["amount"]),
            transfer["created_at"],
        ),
    )
    _conn.commit()


def find_transfers_by_owner(owner: str) -> list[dict]:
    columns = ["id", "owner_name", "from_account", "to_account", "amount", "created_at"]
    cursor = _conn.execute(
        "SELECT id, owner_name, from_account, to_account, amount, created_at "
        "FROM transfer_log WHERE owner_name = ?",
        (owner,),
    )
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


_ROOT = Path(__file__).resolve().parents[2]


def archive_statements(filename: str) -> int:
    """Archive reports/ into a .tgz file. filename must be alphanumeric+dash/underscore."""
    if not re.fullmatch(r"[a-zA-Z0-9_\-]+", filename):
        return 1
    archive_dir = _ROOT / config.ARCHIVE_DIR
    archive_dir.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        ["tar", "czf", str(archive_dir / f"{filename}.tgz"), "reports/"],
        cwd=str(_ROOT),
        check=False,
    )
    return result.returncode
