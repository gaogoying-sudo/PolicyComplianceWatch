# -*- coding: utf-8 -*-

import json
import os
import sqlite3
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import scripts.run_certification_refresh as refresh_module

from scripts.run_certification_refresh import (
    PRIVATE_DATA_ROOT,
    ROOT,
    atomic_private_write,
    build_snapshot,
    classify_text,
    open_read_only,
    require_output_under,
    sanitize_excerpt,
    sanitize_source_url,
)


class CertificationRefreshTests(unittest.TestCase):
    def test_compliance_watch_dispatch_does_not_load_legacy_redactor(self) -> None:
        with patch.object(
            refresh_module,
            "load_credential_redactor",
            side_effect=AssertionError("legacy dependency must stay lazy"),
        ), patch.object(
            refresh_module.sys,
            "argv",
            ["run_certification_refresh.py", "compliance-watch", "health"],
        ), patch(
            "src.compliance_watch.cli.main", return_value=0
        ) as compliance_watch_main:
            self.assertEqual(refresh_module.main(), 0)
        compliance_watch_main.assert_called_once_with(["health"])

    def test_classifies_multiple_certification_domains(self) -> None:
        categories, terms = classify_text("EMC辐射超标，需要补测并做关键件变更评估")
        self.assertIn("emc", categories)
        self.assertIn("certification", categories)
        self.assertIn("change", categories)
        self.assertIn("EMC", terms)

    def test_ascii_abbreviation_requires_a_boundary(self) -> None:
        categories, terms = classify_text("the left panel was updated")
        self.assertNotIn("emc", categories)
        self.assertNotIn("EFT", terms)
        categories, terms = classify_text("3.0EMC专项")
        self.assertIn("emc", categories)
        self.assertIn("EMC", terms)

    def test_does_not_treat_generic_report_as_certification(self) -> None:
        categories, terms = classify_text("本周研发进度报告已经发出")
        self.assertEqual(categories, [])
        self.assertEqual(terms, [])

    def test_sanitizes_markup_and_credentials(self) -> None:
        excerpt = sanitize_excerpt(
            "<p>送测资料 token=abc123 access_token=secret-value "
            "password:demo</p> Authorization: Bearer longer-secret-value"
        )
        for secret in ("abc123", "secret-value", "demo", "longer-secret-value"):
            self.assertNotIn(secret, excerpt)
        self.assertGreaterEqual(excerpt.casefold().count("[redacted]"), 4)

    def test_sanitizes_source_url(self) -> None:
        source = sanitize_source_url(
            "https://example.test/a?access_token=TOP-SECRET&position=7"
        )
        self.assertNotIn("TOP-SECRET", source)
        self.assertIn("position=7", source)
        self.assertEqual(sanitize_source_url("http://example.test/a"), "")
        self.assertEqual(sanitize_source_url("javascript:alert(1)"), "")

    def test_truncates_excerpt(self) -> None:
        excerpt = sanitize_excerpt("认证" * 200, limit=20)
        self.assertEqual(len(excerpt), 20)
        self.assertTrue(excerpt.endswith("…"))

    def test_output_paths_are_restricted_to_private_roots(self) -> None:
        allowed = require_output_under(
            ROOT / "data/private/example.json", PRIVATE_DATA_ROOT
        )
        self.assertEqual(allowed, (ROOT / "data/private/example.json").resolve())
        with self.assertRaises(ValueError):
            require_output_under(ROOT / "README.md", PRIVATE_DATA_ROOT)

    def test_private_write_is_atomic_and_owner_only(self) -> None:
        PRIVATE_DATA_ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(PRIVATE_DATA_ROOT, 0o700)
        with tempfile.TemporaryDirectory(dir=PRIVATE_DATA_ROOT) as directory:
            path = Path(directory) / "artifact.json"
            atomic_private_write(path, "{}\n")
            self.assertEqual(path.read_text(encoding="utf-8"), "{}\n")
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_read_only_connection_and_snapshot_scope(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "work.sqlite"
            catalog = root / "catalog.json"
            spaces = root / "spaces.json"
            health = root / "health.json"
            self._create_database(database)
            catalog.write_text(
                json.dumps(
                    {
                        "generated_at": "2026-07-03T00:00:00+08:00",
                        "summary": {"documents": 1},
                        "documents": [
                            {
                                "title": "EMC设计要求",
                                "updated_at": "2026-07-02T00:00:00+08:00",
                                "source_url": "https://example.test/doc",
                                "body_status": "ready",
                                "doc_type": "docx",
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            spaces.write_text(
                json.dumps({"spaces": [{"name": "认证&知识产权", "enabled": False}]}),
                encoding="utf-8",
            )
            health.write_text(
                json.dumps({"generated_at": "2026-07-03", "status": "ok"}),
                encoding="utf-8",
            )

            with open_read_only(database) as connection:
                with self.assertRaises(sqlite3.OperationalError):
                    connection.execute("INSERT INTO chats VALUES ('c3', '禁止写入')")

            snapshot = build_snapshot(
                database, catalog, spaces, health, "2026-07-01", 1
            )
            self.assertEqual(snapshot["source"]["counts"]["messages"], 4)
            self.assertEqual(snapshot["source"]["scanned_messages"], 2)
            self.assertEqual(snapshot["messages"]["candidate_messages"], 2)
            self.assertEqual(snapshot["messages"]["candidate_groups"], 2)
            self.assertEqual(
                {group["chat_id"] for group in snapshot["messages"]["groups"]},
                {"c1", "c2"},
            )
            self.assertTrue(
                all(
                    group["evidence_status"] == "candidate"
                    for group in snapshot["messages"]["groups"]
                )
            )

    @staticmethod
    def _create_database(path: Path) -> None:
        with sqlite3.connect(path) as connection:
            connection.executescript(
                """
                CREATE TABLE chats (chat_id TEXT PRIMARY KEY, name TEXT);
                CREATE TABLE messages (
                    message_id TEXT PRIMARY KEY,
                    chat_id TEXT,
                    content TEXT,
                    message_link TEXT,
                    create_time TEXT,
                    deleted INTEGER
                );
                CREATE TABLE documents (doc_token TEXT, update_time TEXT);
                CREATE TABLE document_chunks (chunk_id TEXT);
                CREATE TABLE feishu_tasks (
                    summary TEXT, url TEXT, created_at TEXT, due_at TEXT,
                    completed INTEGER, overdue INTEGER
                );
                INSERT INTO chats VALUES ('c1', '同名群'), ('c2', '同名群');
                INSERT INTO messages VALUES
                    ('m1', 'c1', 'EMC辐射超标', 'https://example.test/m1', '2026-07-01 09:00', 0),
                    ('m2', 'c2', '安规测试待确认', 'https://example.test/m2', '2026-07-02 09:00', 0),
                    ('m3', 'c1', '认证但已删除', 'https://example.test/m3', '2026-07-03 09:00', 1),
                    ('m4', 'c1', '认证但早于窗口', 'https://example.test/m4', '2026-06-30 09:00', 0);
                INSERT INTO documents VALUES ('d1', '2026-07-02');
                INSERT INTO document_chunks VALUES ('k1');
                INSERT INTO feishu_tasks VALUES ('普通任务', '', '', '', 0, 0);
                """
            )


if __name__ == "__main__":
    unittest.main()
