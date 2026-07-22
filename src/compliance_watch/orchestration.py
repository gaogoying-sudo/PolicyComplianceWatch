"""Deterministic single-entrypoint orchestration with locks, logs, and receipts."""

from __future__ import annotations

import json
import os
import re
import tempfile
import fcntl
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Iterator, Optional

from .backups import (
    BackupError,
    create_backup as create_backup_bundle,
    prune_retention_plan,
    restore_backup as restore_backup_bundle,
    restore_drill as run_restore_drill,
    verify_backup as verify_backup_bundle,
)
from .config import RuntimePaths
from .connectors import build_connectors
from .discovery import DiscoveryStats, discover_candidates, recommended_candidates
from .monitoring import notification_preview, simulate_controlled_change
from .security import safe_excerpt, stable_id
from .service import ComplianceWatchService
from .storage import Database, json_dump
from .structured_source_verification import verify_manifest
from .structured_sources import import_manifest


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


MONITORING_INTERVALS = {
    "daily": timedelta(days=1),
    "weekly": timedelta(days=7),
    "monthly": timedelta(days=30),
}
FAILED_FETCH_RETRY_INTERVAL = timedelta(days=1)


def _monitoring_target_due(target: dict[str, Any], current: datetime) -> bool:
    frequency = str(target.get("frequency") or "weekly")
    if frequency == "manual":
        return False
    interval = (
        FAILED_FETCH_RETRY_INTERVAL
        if target.get("last_fetch_status") == "failed"
        else MONITORING_INTERVALS.get(frequency)
    )
    if interval is None:
        return True
    last_observed_at = (
        target.get("last_fetch_at")
        if target.get("last_fetch_status") == "failed"
        else target.get("last_success_at") or target.get("last_fetch_at")
    )
    if not last_observed_at:
        return True
    try:
        observed = datetime.fromisoformat(str(last_observed_at))
    except ValueError:
        return True
    if observed.tzinfo is None:
        observed = observed.replace(tzinfo=current.tzinfo)
    return current >= observed.astimezone(current.tzinfo) + interval


def _atomic_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    descriptor, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            descriptor = -1
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        os.chmod(path, 0o600)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        if temporary.exists():
            temporary.unlink()


@contextmanager
def run_lock(paths: RuntimePaths) -> Iterator[None]:
    paths.ensure_private_directories()
    lock = paths.private_root / "run.lock"
    flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(lock, flags, 0o600)
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (BlockingIOError, OSError) as exc:
        if "descriptor" in locals():
            os.close(descriptor)
        raise RuntimeError("compliance_watch_run_locked") from exc
    try:
        os.ftruncate(descriptor, 0)
        os.lseek(descriptor, 0, os.SEEK_SET)
        os.write(descriptor, json_dump({"pid": os.getpid(), "started_at": now_iso()}).encode("utf-8"))
        os.fsync(descriptor)
        yield
    finally:
        fcntl.flock(descriptor, fcntl.LOCK_UN)
        os.close(descriptor)


class Orchestrator:
    def __init__(
        self,
        paths: Optional[RuntimePaths] = None,
        *,
        initialize: bool = True,
    ):
        self.paths = paths or RuntimePaths.default()
        self.database = Database(self.paths)
        if initialize:
            self.database.initialize()
        self.service = ComplianceWatchService(self.paths) if initialize else None

    def _start(self, mode: str) -> tuple[str, str]:
        started = now_iso()
        run_id = stable_id("cwrun", mode, started, os.getpid(), time.time_ns())
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO ingest_runs(run_id,mode,started_at,status) VALUES(?,?,?,?)",
                (run_id, mode, started, "running"),
            )
        self._log(run_id, "run_started", "info", {"mode": mode})
        return run_id, started

    def _finish(self, run_id: str, receipt: dict[str, Any]) -> dict[str, Any]:
        receipt["completed_at"] = now_iso()
        with self.database.transaction() as connection:
            connection.execute(
                "UPDATE ingest_runs SET completed_at=?,status=?,receipt_json=? WHERE run_id=?",
                (receipt["completed_at"], receipt["status"], json_dump(receipt), run_id),
            )
        _atomic_json(self.paths.report_root / "runs" / f"{run_id}.json", receipt)
        self._log(
            run_id,
            "run_completed",
            "info" if receipt["status"] == "success" else "warn",
            {
                "mode": receipt["mode"],
                "status": receipt["status"],
                "documents_scanned": receipt["documents_scanned"],
                "sources_discovered": receipt["sources_discovered"],
                "targets_checked": receipt["targets_checked"],
                "fetch_failed": receipt["fetch_failed"],
                "changes_created": receipt["changes_created"],
            },
        )
        return receipt

    def _detached_start(self, mode: str) -> tuple[str, str]:
        """Start a recovery operation without requiring the live database."""
        started = now_iso()
        run_id = stable_id("cwrun", mode, started, os.getpid(), time.time_ns())
        self._log(run_id, "run_started", "info", {"mode": mode})
        return run_id, started

    def _detached_finish(
        self,
        run_id: str,
        receipt: dict[str, Any],
        *,
        persist_database: bool,
        persistence_required: bool = False,
    ) -> dict[str, Any]:
        """Persist recovery evidence even when the live database is unavailable."""
        receipt["completed_at"] = now_iso()
        receipt["live_database_receipt_persisted"] = False
        if persist_database:
            receipt["live_database_receipt_persisted"] = True
            try:
                self.database.initialize()
                with self.database.transaction() as connection:
                    connection.execute(
                        """
                        INSERT INTO ingest_runs(
                            run_id,mode,started_at,completed_at,status,receipt_json
                        ) VALUES(?,?,?,?,?,?)
                        ON CONFLICT(run_id) DO UPDATE SET
                            completed_at=excluded.completed_at,
                            status=excluded.status,
                            receipt_json=excluded.receipt_json
                        """,
                        (
                            run_id,
                            receipt["mode"],
                            receipt["started_at"],
                            receipt["completed_at"],
                            receipt["status"],
                            json_dump(receipt),
                        ),
                    )
            except Exception as error:
                receipt["live_database_receipt_persisted"] = False
                if persistence_required and receipt["status"] == "success":
                    receipt["status"] = "partial"
                if persistence_required:
                    receipt["errors"].append(
                        {
                            "stage": "recovery_receipt_persistence",
                            "error_code": safe_excerpt(type(error).__name__, 80),
                        }
                    )
        _atomic_json(self.paths.report_root / "runs" / f"{run_id}.json", receipt)
        self._log(
            run_id,
            "run_completed",
            "info" if receipt["status"] == "success" else "warn",
            {
                "mode": receipt["mode"],
                "status": receipt["status"],
                "files_verified": receipt.get("files_verified", 0),
                "files_restored": receipt.get("files_restored", 0),
                "external_writes": receipt.get("external_writes", 0),
            },
        )
        return receipt

    def _log(self, run_id: str, event: str, level: str, fields: dict[str, Any]) -> None:
        self.paths.logs_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = self.paths.logs_root / (datetime.now().astimezone().date().isoformat() + ".jsonl")
        entry = {
            "timestamp": now_iso(),
            "level": level,
            "event": event,
            "run_id": run_id,
            **fields,
        }
        descriptor = os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o600)
        try:
            os.write(descriptor, (json_dump(entry) + "\n").encode("utf-8"))
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        os.chmod(path, 0o600)

    @staticmethod
    def _empty_receipt(run_id: str, mode: str, started_at: str) -> dict[str, Any]:
        return {
            "schema": "compliance-watch-run-receipt/v1",
            "run_id": run_id,
            "mode": mode,
            "started_at": started_at,
            "completed_at": "",
            "status": "success",
            "connectors_checked": 0,
            "documents_scanned": 0,
            "sources_discovered": 0,
            "targets_checked": 0,
            "fetch_success": 0,
            "fetch_failed": 0,
            "snapshots_created": 0,
            "changes_created": 0,
            "noise_filtered": 0,
            "notifications_previewed": 0,
            "external_writes": 0,
            "errors": [],
        }

    def _register_connector(self, health: dict[str, Any]) -> None:
        checked = now_iso()
        with self.database.transaction() as connection:
            connection.execute(
                """
                INSERT INTO connector_registry(
                    connector_id,connector_type,label,status,coverage_status,item_count,
                    latest_item_at,checkpoint_json,detail_json,checked_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(connector_id) DO UPDATE SET
                    connector_type=excluded.connector_type,label=excluded.label,
                    status=excluded.status,coverage_status=excluded.coverage_status,
                    item_count=excluded.item_count,latest_item_at=excluded.latest_item_at,
                    checkpoint_json=excluded.checkpoint_json,detail_json=excluded.detail_json,
                    checked_at=excluded.checked_at
                """,
                (
                    health["connector_id"],
                    health["connector_type"],
                    health["label"],
                    health["status"],
                    health["coverage_status"],
                    health["item_count"],
                    health["latest_item_at"],
                    json_dump(health["checkpoint"]),
                    json_dump(health["detail"]),
                    checked,
                ),
            )
            connection.execute(
                """
                INSERT INTO sync_checkpoints(connector_id,checkpoint_json,updated_at)
                VALUES(?,?,?) ON CONFLICT(connector_id) DO UPDATE SET
                    checkpoint_json=excluded.checkpoint_json,updated_at=excluded.updated_at
                """,
                (health["connector_id"], json_dump(health["checkpoint"]), checked),
            )

    def inventory(self) -> dict[str, Any]:
        with run_lock(self.paths):
            run_id, started = self._start("inventory")
            receipt = self._empty_receipt(run_id, "inventory", started)
            for connector in build_connectors(self.paths):
                try:
                    health = connector.health().as_dict()
                    self._register_connector(health)
                    receipt["connectors_checked"] += 1
                    receipt["documents_scanned"] += int(health["item_count"])
                    if health["status"] != "healthy":
                        receipt["status"] = "partial"
                except Exception as error:  # connector isolation is intentional
                    receipt["status"] = "partial"
                    receipt["errors"].append(
                        {
                            "stage": "connector_health",
                            "connector_id": connector.connector_id,
                            "error_code": safe_excerpt(type(error).__name__, 80),
                        }
                    )
            return self._finish(run_id, receipt)

    def discover(self) -> dict[str, Any]:
        with run_lock(self.paths):
            run_id, started = self._start("discover")
            receipt = self._empty_receipt(run_id, "discover", started)
            aggregate = DiscoveryStats()
            for connector in build_connectors(self.paths):
                try:
                    health = connector.health().as_dict()
                    self._register_connector(health)
                    receipt["connectors_checked"] += 1
                    stats = discover_candidates(self.database, connector.inventory())
                    for key, value in stats.as_dict().items():
                        setattr(aggregate, key, getattr(aggregate, key) + value)
                    self._log(
                        run_id,
                        "connector_discovery_completed",
                        "info",
                        {
                            "connector_id": connector.connector_id,
                            "records_scanned": stats.records_scanned,
                            "candidate_mutations": stats.candidates_created + stats.candidates_updated,
                        },
                    )
                    if health["status"] != "healthy":
                        receipt["status"] = "partial"
                except Exception as error:  # one degraded source must not block other local mirrors
                    receipt["status"] = "partial"
                    receipt["errors"].append(
                        {
                            "stage": "discover",
                            "connector_id": connector.connector_id,
                            "error_code": safe_excerpt(type(error).__name__ + ":" + str(error), 160),
                        }
                    )
            receipt["documents_scanned"] = aggregate.records_scanned
            receipt["sources_discovered"] = aggregate.candidates_created
            receipt["source_observations_updated"] = aggregate.candidates_updated
            receipt["evidence_created"] = aggregate.evidence_created
            receipt["recommended_active_test"] = len(recommended_candidates(self.database, 30))
            result = self._finish(run_id, receipt)
            self.write_report()
            return result

    def register_structured_sources(self) -> dict[str, Any]:
        """Import the fixed private registry manifest without reading source bodies."""
        with run_lock(self.paths):
            run_id, started = self._start("structured_source_registry")
            receipt = self._empty_receipt(run_id, "structured_source_registry", started)
            manifest = self.paths.private_root / "structured-sources.v1.json"
            try:
                result = import_manifest(self.database, manifest)
                receipt.update(
                    {
                        "structured_sources_seen": result["seen"],
                        "structured_sources_created": result["created"],
                        "structured_sources_versioned": result["versioned"],
                        "structured_sources_unchanged": result["unchanged"],
                        "manifest_schema": result["manifest_schema"],
                    }
                )
                self._log(
                    run_id,
                    "structured_source_registry_imported",
                    "info",
                    {
                        "sources_seen": result["seen"],
                        "sources_created": result["created"],
                        "sources_versioned": result["versioned"],
                        "sources_unchanged": result["unchanged"],
                    },
                )
            except Exception as error:
                receipt["status"] = "failed"
                receipt["errors"].append(
                    {
                        "stage": "structured_source_registry",
                        "error_code": safe_excerpt(
                            f"{type(error).__name__}:{str(error)}", 120
                        ),
                    }
                )
            receipt["external_writes"] = 0
            receipt["upstream_write"] = False
            return self._finish(run_id, receipt)

    def verify_structured_sources(self, *, client: Any = None) -> dict[str, Any]:
        """Verify allowlisted Feishu schemas through bounded read-only calls."""

        with run_lock(self.paths):
            run_id, started = self._start("structured_source_verification")
            receipt = self._empty_receipt(run_id, "structured_source_verification", started)
            manifest = self.paths.private_root / "structured-sources.v1.json"
            try:
                result = verify_manifest(self.database, manifest, client=client)
                receipt.update(
                    {
                        "structured_sources_seen": result["seen"],
                        "structured_sources_resolved_only": result["resolved_only"],
                        "structured_sources_api_verified": result["api_verified"],
                        "structured_sources_records_sampled": result["records_sampled"],
                        "structured_sources_failed": result["failed"],
                        "structured_sources_created": result["structured_sources_created"],
                        "structured_sources_versioned": result["structured_sources_versioned"],
                        "structured_sources_unchanged": result["structured_sources_unchanged"],
                        "field_snapshots_created": result["field_snapshots_created"],
                        "field_snapshots_unchanged": result["field_snapshots_unchanged"],
                        "manifest_schema": result["manifest_schema"],
                        "cli_version": result["cli_version"],
                        "business_values_persisted": False,
                        "errors": result["errors"],
                    }
                )
                if result["failed"]:
                    receipt["status"] = "partial"
                self._log(
                    run_id,
                    "structured_source_verification_completed",
                    "warn" if result["failed"] else "info",
                    {
                        "sources_seen": result["seen"],
                        "api_verified": result["api_verified"],
                        "resolved_only": result["resolved_only"],
                        "failed": result["failed"],
                        "field_snapshots_created": result["field_snapshots_created"],
                    },
                )
            except Exception as error:
                receipt["status"] = "failed"
                receipt["errors"].append(
                    {
                        "stage": "structured_source_verification",
                        "error_code": safe_excerpt(
                            f"{type(error).__name__}:{str(error)}", 120
                        ),
                    }
                )
            receipt["external_writes"] = 0
            receipt["upstream_write"] = False
            return self._finish(run_id, receipt)

    def sync_normative_originals(
        self, *, asset_id: Optional[str] = None
    ) -> dict[str, Any]:
        """Synchronize allowlisted official originals under the shared run lock."""

        with run_lock(self.paths):
            run_id, started = self._start("normative_original_sync")
            receipt = self._empty_receipt(run_id, "normative_original_sync", started)
            try:
                receipt.update(
                    self.service.sync_normative_original_assets(asset_id=asset_id)
                )
            except Exception as error:
                receipt["status"] = "failed"
                receipt["errors"].append(
                    {
                        "stage": "normative_original_sync",
                        "error_code": safe_excerpt(
                            str(error).strip("'")
                            if isinstance(error, (KeyError, ValueError))
                            else type(error).__name__,
                            120,
                        ),
                    }
                )
            receipt["external_writes"] = 0
            receipt["upstream_write"] = False
            return self._finish(run_id, receipt)

    def register_normative_company_originals(self) -> dict[str, Any]:
        """Register licensed company originals under the shared run lock."""

        with run_lock(self.paths):
            run_id, started = self._start("normative_company_original_registration")
            receipt = self._empty_receipt(
                run_id, "normative_company_original_registration", started
            )
            try:
                receipt.update(
                    self.service.register_normative_company_original_assets()
                )
            except Exception as error:
                receipt["status"] = "failed"
                receipt["errors"].append(
                    {
                        "stage": "normative_company_original_registration",
                        "error_code": safe_excerpt(
                            str(error).strip("'")
                            if isinstance(error, (KeyError, ValueError))
                            else type(error).__name__,
                            120,
                        ),
                    }
                )
            receipt["external_writes"] = 0
            receipt["upstream_write"] = False
            return self._finish(run_id, receipt)

    def enable_normative_monitor(
        self,
        source_id: str,
        *,
        actor: str,
        reason: str,
        confirm_single_source_enablement: bool,
    ) -> dict[str, Any]:
        """Enroll one reviewed source under the shared run lock and receipt."""

        with run_lock(self.paths):
            run_id, started = self._start("normative_monitor_enablement")
            receipt = self._empty_receipt(
                run_id, "normative_monitor_enablement", started
            )
            try:
                receipt.update(
                    self.service.enable_normative_monitoring_source(
                        source_id,
                        actor=actor,
                        reason=reason,
                        confirm_single_source_enablement=(
                            confirm_single_source_enablement
                        ),
                    )
                )
            except Exception as error:
                receipt["status"] = "failed"
                receipt["errors"].append(
                    {
                        "stage": "normative_monitor_enablement",
                        "error_code": safe_excerpt(
                            str(error).strip("'")
                            if isinstance(error, (KeyError, ValueError))
                            else type(error).__name__,
                            160,
                        ),
                    }
                )
            receipt["external_writes"] = 0
            receipt["upstream_write"] = False
            return self._finish(run_id, receipt)

    def backup(self) -> dict[str, Any]:
        """Create and verify an owner-only backup of current private product state."""
        with run_lock(self.paths):
            run_id, started = self._detached_start("backup")
            receipt = self._empty_receipt(run_id, "backup", started)
            try:
                receipt.update(create_backup_bundle(self.paths))
            except Exception as error:
                receipt["status"] = "failed"
                if isinstance(error, BackupError):
                    receipt.update(error.context)
                receipt["errors"].append(
                    {
                        "stage": "backup",
                        "error_code": safe_excerpt(
                            error.code if isinstance(error, BackupError) else type(error).__name__,
                            120,
                        ),
                    }
                )
            receipt["external_writes"] = 0
            receipt["upstream_write"] = False
            return self._detached_finish(
                run_id,
                receipt,
                persist_database=self.paths.database.is_file(),
                persistence_required=receipt["status"] == "success",
            )

    def verify_backup(self, backup_id: str) -> dict[str, Any]:
        """Verify a named bundle without requiring or changing the live database."""
        with run_lock(self.paths):
            run_id, started = self._detached_start("verify_backup")
            receipt = self._empty_receipt(run_id, "verify_backup", started)
            try:
                receipt.update(verify_backup_bundle(self.paths, backup_id))
            except Exception as error:
                receipt["status"] = "failed"
                if isinstance(error, BackupError):
                    receipt.update(error.context)
                receipt["errors"].append(
                    {
                        "stage": "verify_backup",
                        "error_code": safe_excerpt(
                            error.code if isinstance(error, BackupError) else type(error).__name__,
                            120,
                        ),
                    }
                )
            receipt["external_writes"] = 0
            receipt["upstream_write"] = False
            return self._detached_finish(
                run_id,
                receipt,
                persist_database=False,
            )

    def restore_drill(self, backup_id: str) -> dict[str, Any]:
        """Restore into an isolated owner-only directory and delete it after verification."""
        with run_lock(self.paths):
            run_id, started = self._detached_start("restore_drill")
            receipt = self._empty_receipt(run_id, "restore_drill", started)
            try:
                receipt.update(run_restore_drill(self.paths, backup_id))
            except Exception as error:
                receipt["status"] = "failed"
                if isinstance(error, BackupError):
                    receipt.update(error.context)
                receipt["errors"].append(
                    {
                        "stage": "restore_drill",
                        "error_code": safe_excerpt(
                            error.code if isinstance(error, BackupError) else type(error).__name__,
                            120,
                        ),
                    }
                )
            receipt["external_writes"] = 0
            receipt["upstream_write"] = False
            return self._detached_finish(
                run_id,
                receipt,
                persist_database=False,
            )

    def restore_backup(
        self,
        backup_id: str,
        *,
        confirm_offline_restore: bool,
    ) -> dict[str, Any]:
        """Restore live private state only behind the explicit offline confirmation gate."""
        with run_lock(self.paths):
            run_id, started = self._detached_start("restore_backup")
            receipt = self._empty_receipt(run_id, "restore_backup", started)
            if not confirm_offline_restore:
                receipt["status"] = "blocked"
                receipt["errors"].append(
                    {
                        "stage": "offline_restore_gate",
                        "error_code": "offline_restore_confirmation_required",
                    }
                )
            else:
                try:
                    receipt.update(
                        restore_backup_bundle(
                            self.paths,
                            backup_id,
                            confirm_offline_restore=True,
                        )
                    )
                except Exception as error:
                    receipt["status"] = "failed"
                    if isinstance(error, BackupError):
                        receipt.update(error.context)
                    receipt["errors"].append(
                        {
                            "stage": "restore_backup",
                            "error_code": safe_excerpt(
                                error.code
                                if isinstance(error, BackupError)
                                else type(error).__name__,
                                120,
                            ),
                        }
                    )
            receipt["external_writes"] = 0
            receipt["upstream_write"] = False
            return self._detached_finish(
                run_id,
                receipt,
                persist_database=self.paths.database.is_file(),
                persistence_required=bool(receipt.get("restored_to_live")),
            )

    def prune_backups(
        self,
        *,
        plan_hash: str,
        actor: str,
        reason: str,
        confirm_retention_prune: bool,
    ) -> dict[str, Any]:
        """Delete only the exact current manual-ready retention plan."""

        with run_lock(self.paths):
            run_id, started = self._start("retention_prune")
            receipt = self._empty_receipt(run_id, "retention_prune", started)
            receipt.update(
                {
                    "plan_hash": safe_excerpt(plan_hash, 64),
                    "actor": safe_excerpt(actor, 120),
                    "reason": safe_excerpt(reason, 1000),
                    "automatic_prune": False,
                    "web_delete_enabled": False,
                }
            )
            if not confirm_retention_prune:
                receipt["status"] = "blocked"
                receipt["errors"].append(
                    {
                        "stage": "retention_prune_gate",
                        "error_code": "retention_prune_confirmation_required",
                    }
                )
            elif not re.fullmatch(r"[0-9a-f]{64}", plan_hash):
                receipt["status"] = "blocked"
                receipt["errors"].append(
                    {
                        "stage": "retention_prune_gate",
                        "error_code": "retention_plan_hash_invalid",
                    }
                )
            elif len(receipt["actor"].strip()) < 2 or len(receipt["reason"].strip()) < 4:
                receipt["status"] = "blocked"
                receipt["errors"].append(
                    {
                        "stage": "retention_prune_gate",
                        "error_code": "retention_prune_audit_context_required",
                    }
                )
            else:
                try:
                    retention = self.service.backup_retention()
                    policy = retention.get("policy") or {}
                    plan = retention["plan"]
                    if policy.get("status") != "manual_ready":
                        receipt["status"] = "blocked"
                        receipt["errors"].append(
                            {
                                "stage": "retention_prune_gate",
                                "error_code": "retention_policy_not_manual_ready",
                            }
                        )
                    elif plan["plan_hash"] != plan_hash:
                        receipt["status"] = "blocked"
                        receipt["errors"].append(
                            {
                                "stage": "retention_prune_gate",
                                "error_code": "retention_plan_stale",
                            }
                        )
                    else:
                        receipt.update(prune_retention_plan(self.paths, plan))
                except Exception as error:
                    receipt["status"] = "failed"
                    if isinstance(error, BackupError):
                        receipt.update(error.context)
                    receipt["errors"].append(
                        {
                            "stage": "retention_prune",
                            "error_code": safe_excerpt(
                                error.code
                                if isinstance(error, BackupError)
                                else type(error).__name__,
                                120,
                            ),
                        }
                    )
            receipt["external_writes"] = 0
            receipt["upstream_write"] = False
            return self._finish(run_id, receipt)

    def monitor(
        self,
        *,
        dry_run: bool,
        no_send: bool,
        simulate_change: bool,
    ) -> dict[str, Any]:
        with run_lock(self.paths):
            run_id, started = self._start("monitor")
            receipt = self._empty_receipt(run_id, "monitor", started)
            receipt.update(
                {
                    "execution_mode": "preflight_only" if dry_run else "monitor",
                    "targets_planned": 0,
                    "targets_deferred_by_frequency": 0,
                    "manual_targets_skipped": 0,
                    "no_send_requested": bool(no_send),
                    "simulate_change_requested": bool(simulate_change),
                    "notification_mode": "local_preview_only",
                    "dispatch_available": False,
                    "dispatch_attempted": False,
                    "readback_status": "not_attempted",
                    "upstream_write": False,
                }
            )
            targets = self.database.query(
                """
                SELECT t.target_id,t.frequency,
                       (SELECT MAX(run.completed_at) FROM fetch_runs run
                        WHERE run.target_id=t.target_id) AS last_fetch_at,
                       (SELECT MAX(run.completed_at) FROM fetch_runs run
                        WHERE run.target_id=t.target_id
                          AND run.status='success') AS last_success_at,
                       (SELECT run.status FROM fetch_runs run
                        WHERE run.target_id=t.target_id
                        ORDER BY run.started_at DESC LIMIT 1) AS last_fetch_status
                FROM monitor_targets t
                JOIN source_entities s ON s.source_id=t.source_id
                WHERE t.status IN ('active_test','active')
                  AND s.status IN ('active_test','active')
                ORDER BY t.created_at
                """
            )
            current = datetime.now().astimezone()
            manual_targets = [row for row in targets if row["frequency"] == "manual"]
            due_targets = [
                row for row in targets if _monitoring_target_due(row, current)
            ]
            receipt["targets_planned"] = len(due_targets)
            receipt["targets_deferred_by_frequency"] = (
                len(targets) - len(manual_targets) - len(due_targets)
            )
            receipt["manual_targets_skipped"] = len(manual_targets)
            if dry_run:
                return self._finish(run_id, receipt)
            successful_targets: list[str] = []
            for row in due_targets:
                receipt["targets_checked"] += 1
                result = self.service.test_fetch(row["target_id"], run_id)
                if result["status"] == "success":
                    receipt["fetch_success"] += 1
                    successful_targets.append(row["target_id"])
                    if result.get("snapshot_created"):
                        receipt["snapshots_created"] += 1
                    if result.get("event_created"):
                        receipt["changes_created"] += 1
                        notification_preview(self.database, self.paths, result["event_id"])
                        receipt["notifications_previewed"] += 1
                else:
                    receipt["fetch_failed"] += 1
                    receipt["status"] = "partial"
                    receipt["errors"].append(
                        {
                            "stage": "fetch",
                            "target_id": row["target_id"],
                            "error_code": result.get("error_code", "fetch_failed"),
                        }
                    )
            if simulate_change:
                target_id = successful_targets[0] if successful_targets else (
                    due_targets[0]["target_id"] if due_targets else ""
                )
                if target_id:
                    try:
                        event, created = simulate_controlled_change(
                            self.database, self.paths, target_id
                        )
                        if created:
                            receipt["changes_created"] += 1
                        notification_preview(self.database, self.paths, event["event_id"])
                        receipt["notifications_previewed"] += 1
                        receipt["controlled_event_id"] = event["event_id"]
                        receipt["controlled_event_created"] = created
                    except Exception as error:
                        receipt["status"] = "partial"
                        receipt["errors"].append(
                            {
                                "stage": "controlled_diff",
                                "error_code": safe_excerpt(type(error).__name__ + ":" + str(error), 160),
                            }
                        )
            receipt["external_writes"] = 0
            receipt["upstream_write"] = False
            return self._finish(run_id, receipt)

    def bootstrap_normative_monitoring(
        self,
        *,
        actor: str,
        reason: str,
        confirm_reviewed_scope: bool,
        dry_run: bool,
    ) -> dict[str, Any]:
        """Idempotently enroll and baseline every eligible verified source."""

        with run_lock(self.paths):
            run_id, started = self._start("normative_monitoring_bootstrap")
            receipt = self._empty_receipt(
                run_id, "normative_monitoring_bootstrap", started
            )
            receipt.update(
                {
                    "execution_mode": "preflight_only" if dry_run else "bootstrap",
                    "targets_planned": 0,
                    "targets_created": 0,
                    "targets_existing": 0,
                    "targets_paused": 0,
                    "targets_baseline_reused": 0,
                    "manual_query_sources": 0,
                    "catalog_reuse_sources": 0,
                    "notification_mode": "local_preview_only",
                    "dispatch_available": False,
                    "dispatch_attempted": False,
                    "upstream_write": False,
                }
            )
            if not dry_run and not confirm_reviewed_scope:
                receipt["status"] = "blocked"
                receipt["errors"].append(
                    {
                        "stage": "normative_monitoring_bootstrap_gate",
                        "error_code": "reviewed_scope_confirmation_required",
                    }
                )
                return self._finish(run_id, receipt)

            coverage = self.service.normative_monitoring_coverage()
            maintained_sources = [
                source
                for item in coverage["items"]
                for source in item["sources"]
            ]
            reused_sources = list(coverage["catalog_reuse"]["items"])
            receipt["catalog_reuse_sources"] = len(reused_sources)
            sources = sorted(
                maintained_sources + reused_sources,
                key=lambda item: item["source_id"],
            )
            automatic_sources = [
                source
                for source in sources
                if source["capture_mode"] != "manual_query"
            ]
            receipt["targets_planned"] = len(automatic_sources)
            receipt["manual_query_sources"] = len(sources) - len(automatic_sources)
            receipt["coverage_before"] = {
                "operational_source_count": coverage["summary"][
                    "operational_source_count"
                ],
                "automatic_monitoring_source_count": coverage["summary"][
                    "operational_automatic_monitoring_source_count"
                ],
                "automatic_unconfigured_source_count": coverage["summary"][
                    "operational_automatic_unconfigured_source_count"
                ],
            }
            if dry_run:
                return self._finish(run_id, receipt)

            for source in automatic_sources:
                if source["monitoring_status"] == "paused":
                    receipt["targets_paused"] += 1
                    receipt["status"] = "partial"
                    receipt["errors"].append(
                        {
                            "stage": "enrollment",
                            "source_id": source["source_id"],
                            "error_code": "existing_target_paused",
                        }
                    )
                    continue
                try:
                    enrollment = self.service.enable_normative_monitoring_source(
                        source["source_id"],
                        actor=actor,
                        reason=reason,
                        confirm_single_source_enablement=True,
                    )
                    if enrollment["created"]:
                        receipt["targets_created"] += 1
                    else:
                        receipt["targets_existing"] += 1
                except Exception as error:
                    receipt["status"] = "partial"
                    receipt["errors"].append(
                        {
                            "stage": "enrollment",
                            "source_id": source["source_id"],
                            "error_code": safe_excerpt(
                                type(error).__name__ + ":" + str(error), 160
                            ),
                        }
                    )
                    continue

                last_good = self.database.one(
                    """
                    SELECT snapshot_id FROM snapshots
                    WHERE target_id=? AND is_last_good=1
                    ORDER BY fetched_at DESC LIMIT 1
                    """,
                    (enrollment["target"]["target_id"],),
                )
                if not enrollment["created"] and last_good:
                    receipt["targets_baseline_reused"] += 1
                    continue

                receipt["targets_checked"] += 1
                try:
                    result = self.service.test_fetch(
                        enrollment["target"]["target_id"], run_id
                    )
                except Exception as error:
                    receipt["fetch_failed"] += 1
                    receipt["status"] = "partial"
                    receipt["errors"].append(
                        {
                            "stage": "baseline_fetch",
                            "source_id": source["source_id"],
                            "target_id": enrollment["target"]["target_id"],
                            "error_code": safe_excerpt(
                                type(error).__name__ + ":" + str(error), 160
                            ),
                        }
                    )
                    continue
                if result["status"] == "success":
                    receipt["fetch_success"] += 1
                    if result.get("snapshot_created"):
                        receipt["snapshots_created"] += 1
                    if result.get("event_created"):
                        receipt["changes_created"] += 1
                        notification_preview(
                            self.database, self.paths, result["event_id"]
                        )
                        receipt["notifications_previewed"] += 1
                else:
                    receipt["fetch_failed"] += 1
                    receipt["status"] = "partial"
                    receipt["errors"].append(
                        {
                            "stage": "baseline_fetch",
                            "source_id": source["source_id"],
                            "target_id": enrollment["target"]["target_id"],
                            "error_code": result.get(
                                "error_code", "fetch_failed"
                            ),
                        }
                    )

            after = self.service.normative_monitoring_coverage()
            receipt["coverage_after"] = {
                "operational_source_count": after["summary"][
                    "operational_source_count"
                ],
                "automatic_monitoring_source_count": after["summary"][
                    "operational_automatic_monitoring_source_count"
                ],
                "automatic_unconfigured_source_count": after["summary"][
                    "operational_automatic_unconfigured_source_count"
                ],
                "last_good_source_count": after["summary"][
                    "operational_last_good_source_count"
                ],
                "available_original_source_count": after["summary"][
                    "operational_available_original_source_count"
                ],
            }
            receipt["external_writes"] = 0
            return self._finish(run_id, receipt)

    def test_fetch(self, target_id: str) -> dict[str, Any]:
        with run_lock(self.paths):
            run_id, started = self._start("test_fetch")
            receipt = self._empty_receipt(run_id, "test_fetch", started)
            receipt["targets_checked"] = 1
            result = self.service.test_fetch(target_id, run_id)
            if result["status"] == "success":
                receipt["fetch_success"] = 1
                receipt["snapshots_created"] = int(bool(result.get("snapshot_created")))
                receipt["changes_created"] = int(bool(result.get("event_created")))
            else:
                receipt["status"] = "failed"
                receipt["fetch_failed"] = 1
                receipt["errors"].append(
                    {"stage": "fetch", "target_id": target_id, "error_code": result["error_code"]}
                )
            receipt["result"] = result
            return self._finish(run_id, receipt)

    def health(self) -> dict[str, Any]:
        registry_rows = self.database.query(
            """
            SELECT connector_id,label,status,coverage_status,item_count,latest_item_at,checked_at
            FROM connector_registry ORDER BY connector_id
            """
        )
        registry = {item["connector_id"]: item for item in registry_rows}
        generated_at = now_iso()
        connectors: list[dict[str, Any]] = []
        for connector in build_connectors(self.paths):
            try:
                live = connector.health().as_dict()
                item = {
                    "connector_id": live["connector_id"],
                    "label": live["label"],
                    "status": live["status"],
                    "coverage_status": live["coverage_status"],
                    "item_count": live["item_count"],
                    "latest_item_at": live["latest_item_at"],
                    "checked_at": generated_at,
                    "inventory_checked_at": registry.get(
                        live["connector_id"], {}
                    ).get("checked_at", ""),
                }
                if live["status"] != "healthy" or live["coverage_status"] != "available":
                    detail = live.get("detail") if isinstance(live.get("detail"), dict) else {}
                    raw_reason = detail.get("reason_code")
                    reason = raw_reason if isinstance(raw_reason, str) else ""
                    if reason not in {
                        "database_missing",
                        "upstream_health_critical",
                        "upstream_health_report_invalid",
                    }:
                        reason = (
                            "connector_unavailable"
                            if live["status"] == "unavailable"
                            else "connector_coverage_partial"
                            if live["coverage_status"] == "partial"
                            else "connector_health_degraded"
                        )
                    item["attention_reason"] = reason
                    critical_count = detail.get("critical_check_count")
                    if isinstance(critical_count, int) and not isinstance(critical_count, bool):
                        item["critical_check_count"] = max(0, min(critical_count, 1000))
                connectors.append(item)
            except Exception:  # health stays available when one connector is malformed
                connectors.append(
                    {
                        "connector_id": connector.connector_id,
                        "label": connector.label,
                        "status": "degraded",
                        "coverage_status": "partial",
                        "item_count": 0,
                        "latest_item_at": "",
                        "checked_at": generated_at,
                        "inventory_checked_at": registry.get(
                            connector.connector_id, {}
                        ).get("checked_at", ""),
                        "attention_reason": "connector_health_check_failed",
                    }
                )
        latest_run = self.database.one(
            "SELECT run_id,mode,started_at,completed_at,status FROM ingest_runs ORDER BY started_at DESC LIMIT 1"
        )
        structured_source_registry = {
            "total": int(
                self.database.scalar("SELECT COUNT(*) FROM structured_source_registry") or 0
            ),
            "attention": int(
                self.database.scalar(
                    "SELECT COUNT(*) FROM structured_source_registry WHERE health_status!='healthy'"
                )
                or 0
            ),
            "api_verified": int(
                self.database.scalar(
                    "SELECT COUNT(*) FROM structured_source_registry WHERE field_snapshot_status='api_verified'"
                )
                or 0
            ),
        }
        return {
            "schema": "compliance-watch-health/v1",
            "status": (
                "degraded"
                if any(item["status"] != "healthy" for item in connectors)
                else "healthy"
            ),
            "generated_at": generated_at,
            "connectors": connectors,
            "latest_run": latest_run,
            "structured_source_registry": structured_source_registry,
            "database_schema_version": self.database.scalar("SELECT MAX(version) FROM schema_migrations"),
            "private_output": True,
            "upstream_write": False,
            "external_delivery_enabled": False,
        }

    def write_report(self) -> Path:
        candidates = recommended_candidates(self.database, 30)
        connectors = self.database.query(
            "SELECT connector_id,label,status,coverage_status,item_count,latest_item_at,checked_at FROM connector_registry ORDER BY connector_id"
        )
        total = self.database.scalar("SELECT COUNT(*) FROM source_candidates") or 0
        official = self.database.scalar(
            "SELECT COUNT(*) FROM source_candidates WHERE official_status='official'"
        ) or 0
        institutional = self.database.scalar(
            "SELECT COUNT(*) FROM source_candidates WHERE official_status='institutional'"
        ) or 0
        lines = [
            "# Compliance Watch 数据勘察与候选来源报告",
            "",
            f"生成时间：{now_iso()}",
            "",
            "> 候选来源仅用于发现与 active_test 审核，不代表法规适用性或公司正式规则。",
            "",
            "## 连接器健康与覆盖",
            "",
            "| 连接器 | 状态 | 覆盖 | 对象数 | 最新对象时间 |",
            "| --- | --- | --- | ---: | --- |",
        ]
        for item in connectors:
            lines.append(
                f"| {item['label']} | {item['status']} | {item['coverage_status']} | {item['item_count']} | {item['latest_item_at'] or '—'} |"
            )
        lines.extend(
            [
                "",
                "## 候选摘要",
                "",
                f"- 候选来源：{total}",
                f"- 官方来源候选：{official}",
                f"- 认证/检测机构候选：{institutional}",
                f"- 推荐首批 active_test：{len(candidates)}",
                "",
                "## 推荐首批 active_test",
                "",
                "| 来源 | 域名 | 地区 | 历史引用 | 置信度 | 证据 |",
                "| --- | --- | --- | ---: | ---: | ---: |",
            ]
        )
        for item in candidates:
            evidence_count = self.database.scalar(
                "SELECT COUNT(*) FROM candidate_evidence WHERE candidate_id=?",
                (item["candidate_id"],),
            ) or 0
            lines.append(
                f"| {item['source_name']} | {item['domain']} | {item['country_or_region']} | "
                f"{item['historical_reference_count']} | {item['confidence']:.2f} | {evidence_count} |"
            )
        lines.extend(
            [
                "",
                "## 安全边界",
                "",
                "- 上游工作管理 SQLite、Obsidian、Knowledge Hub 全部只读。",
                "- 私有状态只写本仓库 `data/private/compliance-watch/`。",
                "- 未启用生产飞书或邮件发送；通知只生成本地预览。",
                "- 网页内容视为不可信数据，不执行其中任何指令。",
                "- 受控模拟事件不得替换真实 last-good 快照。",
                "",
            ]
        )
        path = self.paths.report_root / "inventory-and-candidates.md"
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        descriptor, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
        temporary = Path(name)
        try:
            os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                descriptor = -1
                handle.write("\n".join(lines))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
            os.chmod(path, 0o600)
        finally:
            if descriptor >= 0:
                os.close(descriptor)
            if temporary.exists():
                temporary.unlink()
        return path
