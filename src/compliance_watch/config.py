"""Runtime paths and versioned configuration for Compliance Watch."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class RuntimePaths:
    """All mutable paths are explicit so tests never touch real private state."""

    root: Path
    private_root: Path
    report_root: Path
    database: Path
    snapshots_root: Path
    cache_root: Path
    logs_root: Path
    work_management_db: Path
    work_management_health: Path
    work_management_catalog: Path
    obsidian_vault: Path
    knowledge_hub_db: Path
    connector_config: Path

    @classmethod
    def default(cls) -> "RuntimePaths":
        root = PROJECT_ROOT
        private_root = Path(
            os.environ.get(
                "COMPLIANCE_WATCH_PRIVATE_ROOT",
                root / "data/private/compliance-watch",
            )
        ).expanduser()
        report_root = Path(
            os.environ.get(
                "COMPLIANCE_WATCH_REPORT_ROOT",
                root / "reports/private/compliance-watch",
            )
        ).expanduser()
        return cls(
            root=root,
            private_root=private_root,
            report_root=report_root,
            database=private_root / "compliance_watch.sqlite",
            snapshots_root=private_root / "snapshots",
            cache_root=private_root / "normalized",
            logs_root=private_root / "logs",
            work_management_db=Path(
                os.environ.get(
                    "COMPLIANCE_WATCH_WORK_DB",
                    "/Users/kaf/Documents/工作管理/data/work_radar.sqlite",
                )
            ).expanduser(),
            work_management_health=Path(
                "/Users/kaf/Documents/工作管理/data/work_radar_health.json"
            ),
            work_management_catalog=Path(
                "/Users/kaf/Documents/工作管理/data/document_knowledge_catalog.json"
            ),
            obsidian_vault=Path(
                os.environ.get(
                    "COMPLIANCE_WATCH_OBSIDIAN_VAULT",
                    "/Users/kaf/Documents/Obsidian Vault",
                )
            ).expanduser(),
            knowledge_hub_db=Path(
                os.environ.get(
                    "COMPLIANCE_WATCH_KNOWLEDGE_DB",
                    "/Users/kaf/knowledge-hub/data/knowledge.sqlite",
                )
            ).expanduser(),
            connector_config=root / "configs/compliance-watch/connectors.yaml",
        )

    def ensure_private_directories(self) -> None:
        for path in (
            self.private_root,
            self.report_root,
            self.snapshots_root,
            self.cache_root,
            self.logs_root,
        ):
            path.mkdir(parents=True, exist_ok=True, mode=0o700)
            os.chmod(path, 0o700)


def load_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}
