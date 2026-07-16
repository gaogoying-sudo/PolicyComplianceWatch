"""Small SQLite state store; upstream facts remain read-only and external."""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator, Optional

from .config import RuntimePaths
from .security import ensure_private_file


def json_dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def json_load(value: Any, default: Any) -> Any:
    if not value:
        return default
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return default


class Database:
    def __init__(self, paths: Optional[RuntimePaths] = None):
        self.paths = paths or RuntimePaths.default()

    def initialize(self) -> None:
        self.paths.ensure_private_directories()
        migrations = sorted((self.paths.root / "migrations").glob("[0-9][0-9][0-9]_*.sql"))
        if not migrations:
            raise FileNotFoundError(f"缺少迁移文件：{self.paths.root / 'migrations'}")
        with self.connect() as connection:
            has_registry = connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
            ).fetchone()
            applied = (
                {
                    int(row[0])
                    for row in connection.execute(
                        "SELECT version FROM schema_migrations"
                    ).fetchall()
                }
                if has_registry
                else set()
            )
        for migration in migrations:
            version = int(migration.name[:3])
            if version in applied:
                continue
            with self.connect() as connection:
                connection.executescript(migration.read_text(encoding="utf-8"))
                recorded = connection.execute(
                    "SELECT 1 FROM schema_migrations WHERE version=?", (version,)
                ).fetchone()
                if not recorded:
                    raise RuntimeError(f"迁移未登记版本：{migration.name}")
                connection.commit()
            applied.add(version)
        with self.connect() as connection:
            if connection.execute("PRAGMA foreign_key_check").fetchone():
                raise RuntimeError("数据库迁移后外键检查失败")
        ensure_private_file(self.paths.database)
        for suffix in ("-wal", "-shm"):
            ensure_private_file(Path(str(self.paths.database) + suffix))

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        self.paths.ensure_private_directories()
        connection = sqlite3.connect(self.paths.database, timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = FULL")
        connection.execute("PRAGMA busy_timeout = 15000")
        try:
            yield connection
        finally:
            connection.close()
            ensure_private_file(self.paths.database)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self.connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                yield connection
                connection.commit()
            except Exception:
                connection.rollback()
                raise

    def query(self, sql: str, parameters: Iterable[Any] = ()) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(sql, tuple(parameters)).fetchall()
        return [dict(row) for row in rows]

    def one(self, sql: str, parameters: Iterable[Any] = ()) -> Optional[dict[str, Any]]:
        rows = self.query(sql, parameters)
        return rows[0] if rows else None

    def scalar(self, sql: str, parameters: Iterable[Any] = ()) -> Any:
        with self.connect() as connection:
            row = connection.execute(sql, tuple(parameters)).fetchone()
        return row[0] if row else None

    def audit(
        self,
        event_id: str,
        event_type: str,
        actor: str,
        target_type: str,
        target_id: str,
        before: Any,
        after: Any,
        metadata: Any = None,
        connection: Optional[sqlite3.Connection] = None,
    ) -> None:
        sql = """
            INSERT OR IGNORE INTO audit_log(
                event_id,event_type,actor,target_type,target_id,
                before_json,after_json,metadata_json
            ) VALUES(?,?,?,?,?,?,?,?)
        """
        values = (
            event_id,
            event_type,
            actor,
            target_type,
            target_id,
            json_dump(before),
            json_dump(after),
            json_dump(metadata or {}),
        )
        if connection is not None:
            connection.execute(sql, values)
            return
        with self.transaction() as owned_connection:
            owned_connection.execute(sql, values)
