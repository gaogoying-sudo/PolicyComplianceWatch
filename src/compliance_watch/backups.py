"""Owner-only backup, verification, and offline restore for private product state."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import tempfile
import time
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any, Iterable, Optional
from urllib.parse import quote

from .config import RuntimePaths
from .security import stable_id


BACKUP_SCHEMA_V1 = "compliance-watch-backup/v1"
BACKUP_SCHEMA = "compliance-watch-backup/v2"
SUPPORTED_BACKUP_SCHEMAS = {BACKUP_SCHEMA_V1, BACKUP_SCHEMA}
BACKUP_ID = re.compile(r"^cwbackup_[0-9a-f]{20}$")
SHA256_HEX = re.compile(r"^[0-9a-f]{64}$")
MAX_MANIFEST_BYTES = 4 * 1024 * 1024
SINGLETON_ARCHIVE_PATHS = {
    "database": "state/compliance_watch.sqlite",
    "structured_sources_manifest": "state/structured-sources.v1.json",
    "certification_intake": "state/certification_intake.json",
    "normative_company_manifest": "state/normative-company-sources.v1.json",
}
REFERENCE_ARCHIVE_ROOTS = {
    "snapshot": "snapshots",
    "normalized": "normalized",
    "normative_original": "normative-originals",
}
RESTORE_ROLE_ORDER = {
    "structured_sources_manifest": 0,
    "certification_intake": 1,
    "normative_company_manifest": 2,
    "snapshot": 3,
    "normalized": 4,
    "normative_original": 5,
    "database": 6,
}
BACKUP_SCHEMA_ROLES = {
    BACKUP_SCHEMA_V1: frozenset(
        {
            "database",
            "structured_sources_manifest",
            "certification_intake",
            "snapshot",
            "normalized",
        }
    ),
    BACKUP_SCHEMA: frozenset(RESTORE_ROLE_ORDER),
}
OPTIONAL_COMPONENT_ROLES = {
    BACKUP_SCHEMA_V1: (
        "structured_sources_manifest",
        "certification_intake",
    ),
    BACKUP_SCHEMA: (
        "structured_sources_manifest",
        "certification_intake",
        "normative_company_manifest",
    ),
}


class BackupError(RuntimeError):
    """Stable, non-sensitive failure code for backup operations."""

    def __init__(self, code: str, context: dict[str, Any] | None = None):
        self.code = code
        self.context = dict(context or {})
        super().__init__(code)


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def backups_root(paths: RuntimePaths) -> Path:
    return paths.private_root / "backups"


def _private_directory(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path, 0o700)


def _harden_directories(root: Path) -> None:
    if root.is_symlink():
        raise BackupError("backup_symlink_not_allowed")
    os.chmod(root, 0o700)
    for path in root.rglob("*"):
        if path.is_symlink():
            raise BackupError("backup_symlink_not_allowed")
        if path.is_dir():
            os.chmod(path, 0o700)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _fsync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _copy_private(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(destination.parent, 0o700)
    descriptor, name = tempfile.mkstemp(prefix=f".{destination.name}.", dir=destination.parent)
    temporary = Path(name)
    try:
        os.fchmod(descriptor, 0o600)
        with source.open("rb") as reader, os.fdopen(descriptor, "wb") as writer:
            descriptor = -1
            shutil.copyfileobj(reader, writer, length=1024 * 1024)
            writer.flush()
            os.fsync(writer.fileno())
        os.replace(temporary, destination)
        os.chmod(destination, 0o600)
        _fsync_directory(destination.parent)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        if temporary.exists():
            temporary.unlink()


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    descriptor, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            descriptor = -1
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        os.chmod(path, 0o600)
        _fsync_directory(path.parent)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        if temporary.exists():
            temporary.unlink()


def _read_only_uri(path: Path, *, immutable: bool = False) -> str:
    query = "mode=ro&immutable=1" if immutable else "mode=ro"
    return f"file:{quote(str(path.resolve()), safe='/')}?{query}"


def _quoted_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def _database_facts(path: Path) -> dict[str, Any]:
    try:
        connection = sqlite3.connect(
            _read_only_uri(path, immutable=True), uri=True, timeout=5
        )
        quick_check = connection.execute("PRAGMA quick_check").fetchone()
        if not quick_check or quick_check[0] != "ok":
            raise BackupError("backup_database_quick_check_failed")
        if connection.execute("PRAGMA foreign_key_check").fetchone():
            raise BackupError("backup_database_foreign_key_check_failed")
        tables = sorted(
            row[0]
            for row in connection.execute(
                """
                SELECT name FROM sqlite_master
                WHERE type='table' AND name NOT LIKE 'sqlite_%'
                ORDER BY name
                """
            ).fetchall()
        )
        counts = {
            table: int(
                connection.execute(
                    f"SELECT COUNT(*) FROM {_quoted_identifier(table)}"
                ).fetchone()[0]
            )
            for table in tables
        }
        schema_version = int(
            connection.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()[0]
        )
        snapshot_paths = [
            (row[0], row[1])
            for row in connection.execute(
                "SELECT raw_path,normalized_path FROM snapshots ORDER BY snapshot_id"
            ).fetchall()
        ] if "snapshots" in tables else []
        normative_original_paths = [
            (row[0], row[1], int(row[2]))
            for row in connection.execute(
                """
                SELECT local_relative_path,sha256,byte_size
                FROM normative_original_assets
                WHERE availability_status='available'
                ORDER BY asset_id
                """
            ).fetchall()
        ] if "normative_original_assets" in tables else []
    except sqlite3.Error as error:
        raise BackupError("backup_database_unreadable") from error
    finally:
        if "connection" in locals():
            connection.close()
    return {
        "database_integrity": "ok",
        "database_schema_version": schema_version,
        "table_counts": counts,
        "snapshot_paths": snapshot_paths,
        "normative_original_paths": normative_original_paths,
    }


def _sqlite_backup(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(destination.parent, 0o700)
    source_connection: sqlite3.Connection | None = None
    destination_connection: sqlite3.Connection | None = None
    try:
        source_connection = sqlite3.connect(_read_only_uri(source), uri=True, timeout=15)
        destination_connection = sqlite3.connect(destination)
        source_connection.backup(destination_connection)
        destination_connection.commit()
        destination_connection.execute("PRAGMA journal_mode=DELETE")
    except sqlite3.Error as error:
        raise BackupError("backup_database_copy_failed") from error
    finally:
        if destination_connection is not None:
            destination_connection.close()
        if source_connection is not None:
            source_connection.close()
    for suffix in ("-wal", "-shm"):
        sidecar = Path(str(destination) + suffix)
        if sidecar.exists():
            sidecar.unlink()
    os.chmod(destination, 0o600)
    _fsync_directory(destination.parent)


def _regular_file_under(path: Path, root: Path, error_code: str) -> tuple[Path, Path]:
    try:
        root_resolved = root.resolve(strict=True)
        resolved = path.resolve(strict=True)
    except FileNotFoundError as error:
        raise BackupError(error_code) from error
    if root.is_symlink() or path.is_symlink() or root_resolved not in resolved.parents:
        raise BackupError("backup_source_path_outside_allowlist")
    if not stat.S_ISREG(path.stat().st_mode):
        raise BackupError("backup_source_not_regular_file")
    if stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise BackupError("backup_source_not_owner_only")
    return resolved, resolved.relative_to(root_resolved)


def _entry(role: str, archive_path: str, file_path: Path, relative_path: str = "") -> dict[str, Any]:
    return {
        "role": role,
        "archive_path": archive_path,
        "relative_path": relative_path,
        "size": file_path.stat().st_size,
        "sha256": _sha256(file_path),
    }


def create_backup(
    paths: RuntimePaths,
    *,
    reason: str = "manual",
    allow_missing_referenced: bool = False,
) -> dict[str, Any]:
    paths.ensure_private_directories()
    root = backups_root(paths)
    _private_directory(root)
    if not paths.database.is_file():
        raise BackupError("backup_database_missing")
    backup_id = stable_id("cwbackup", now_iso(), time.time_ns(), os.getpid())
    temporary = Path(tempfile.mkdtemp(prefix=f".{backup_id}.", dir=root))
    os.chmod(temporary, 0o700)
    final = root / backup_id
    published = False
    try:
        database_copy = temporary / "state" / "compliance_watch.sqlite"
        _sqlite_backup(paths.database, database_copy)
        facts = _database_facts(database_copy)
        files = [_entry("database", "state/compliance_watch.sqlite", database_copy)]

        optional_sources = (
            (
                "structured_sources_manifest",
                paths.private_root / "structured-sources.v1.json",
                "state/structured-sources.v1.json",
            ),
            (
                "certification_intake",
                paths.private_root.parent / "certification_intake.json",
                "state/certification_intake.json",
            ),
            (
                "normative_company_manifest",
                paths.private_root / "normative-company-sources.v1.json",
                "state/normative-company-sources.v1.json",
            ),
        )
        optional_component_presence: dict[str, bool] = {}
        for role, source, archive_path in optional_sources:
            present = source.exists()
            optional_component_presence[role] = present
            if not present:
                continue
            source_resolved, _ = _regular_file_under(
                source,
                source.parent,
                f"backup_{role}_missing",
            )
            destination = temporary / archive_path
            _copy_private(source_resolved, destination)
            files.append(_entry(role, archive_path, destination))

        referenced: set[tuple[str, str]] = set()
        missing_referenced: set[tuple[str, str]] = set()
        for raw_path, normalized_path in facts.pop("snapshot_paths"):
            for role, raw, allowed_root, archive_root in (
                ("snapshot", raw_path, paths.snapshots_root, "snapshots"),
                ("normalized", normalized_path, paths.cache_root, "normalized"),
            ):
                try:
                    source, relative = _regular_file_under(
                        Path(raw), allowed_root, "backup_referenced_file_missing"
                    )
                except BackupError as error:
                    if allow_missing_referenced and error.code == "backup_referenced_file_missing":
                        missing_referenced.add((role, str(raw)))
                        continue
                    raise
                relative_text = relative.as_posix()
                key = (role, relative_text)
                if key in referenced:
                    continue
                referenced.add(key)
                archive_path = f"{archive_root}/{relative_text}"
                destination = temporary / archive_path
                _copy_private(source, destination)
                files.append(_entry(role, archive_path, destination, relative_text))

        originals_root = paths.private_root / "normative-originals"
        for raw_path, expected_hash, expected_size in facts.pop(
            "normative_original_paths"
        ):
            try:
                source, relative = _regular_file_under(
                    paths.private_root / raw_path,
                    originals_root,
                    "backup_referenced_file_missing",
                )
            except BackupError as error:
                if allow_missing_referenced and error.code == "backup_referenced_file_missing":
                    missing_referenced.add(("normative_original", str(raw_path)))
                    continue
                raise
            if source.stat().st_size != expected_size or _sha256(source) != expected_hash:
                raise BackupError("backup_normative_original_metadata_mismatch")
            relative_text = relative.as_posix()
            key = ("normative_original", relative_text)
            if key in referenced:
                continue
            referenced.add(key)
            archive_path = f"normative-originals/{relative_text}"
            destination = temporary / archive_path
            _copy_private(source, destination)
            files.append(
                _entry(
                    "normative_original",
                    archive_path,
                    destination,
                    relative_text,
                )
            )

        payload = {
            "schema": BACKUP_SCHEMA,
            "backup_id": backup_id,
            "created_at": now_iso(),
            "reason": reason,
            "database_schema_version": facts["database_schema_version"],
            "database_integrity": facts["database_integrity"],
            "table_counts": facts["table_counts"],
            "file_count": len(files),
            "total_bytes": sum(item["size"] for item in files),
            "missing_referenced_files": len(missing_referenced),
            "completeness": "complete" if not missing_referenced else "incomplete",
            "optional_component_presence": optional_component_presence,
            "files": files,
            "privacy": "owner_only",
            "upstream_write": False,
            "external_writes": 0,
        }
        _write_json(temporary / "manifest.json", payload)
        _harden_directories(temporary)
        os.replace(temporary, final)
        published = True
        os.chmod(final, 0o700)
        _fsync_directory(root)
        verified = verify_backup(paths, backup_id)
        return {
            "backup_id": backup_id,
            "files": verified["files_verified"],
            "bytes": verified["bytes_verified"],
            "database_schema_version": verified["database_schema_version"],
            "database_integrity": verified["database_integrity"],
            "missing_referenced_files": verified["missing_referenced_files"],
            "completeness": verified["completeness"],
            "external_writes": 0,
            "upstream_write": False,
        }
    except Exception as error:
        failure = _cleanup_after_failure(
            temporary,
            error,
            "backup_temporary_cleanup_failed",
        )
        if published:
            failure = _cleanup_after_failure(
                final,
                failure,
                "backup_published_cleanup_failed",
            )
        if failure is error:
            raise
        raise failure from error


def _validated_backup_directory(paths: RuntimePaths, backup_id: str) -> Path:
    if not BACKUP_ID.fullmatch(backup_id):
        raise BackupError("invalid_backup_id")
    root = backups_root(paths)
    if not root.is_dir() or root.is_symlink():
        raise BackupError("backup_root_missing")
    candidate = root / backup_id
    try:
        root_resolved = root.resolve(strict=True)
        resolved = candidate.resolve(strict=True)
    except FileNotFoundError as error:
        raise BackupError("backup_not_found") from error
    if candidate.is_symlink() or resolved.parent != root_resolved or not resolved.is_dir():
        raise BackupError("backup_path_outside_allowlist")
    if stat.S_IMODE(resolved.stat().st_mode) != 0o700:
        raise BackupError("backup_directory_not_owner_only")
    return resolved


def _load_manifest(paths: RuntimePaths, backup_id: str) -> tuple[Path, dict[str, Any]]:
    directory = _validated_backup_directory(paths, backup_id)
    manifest = directory / "manifest.json"
    if manifest.is_symlink() or not manifest.is_file():
        raise BackupError("backup_manifest_missing")
    if manifest.stat().st_size > MAX_MANIFEST_BYTES:
        raise BackupError("backup_manifest_too_large")
    if stat.S_IMODE(manifest.stat().st_mode) != 0o600:
        raise BackupError("backup_manifest_not_owner_only")
    try:
        payload = json.loads(manifest.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise BackupError("backup_manifest_invalid") from error
    if (
        not isinstance(payload, dict)
        or payload.get("schema") not in SUPPORTED_BACKUP_SCHEMAS
    ):
        raise BackupError("backup_manifest_schema_invalid")
    if payload.get("backup_id") != backup_id or not isinstance(payload.get("files"), list):
        raise BackupError("backup_manifest_identity_invalid")
    file_count = payload.get("file_count")
    if (
        isinstance(file_count, bool)
        or not isinstance(file_count, int)
        or file_count != len(payload["files"])
    ):
        raise BackupError("backup_manifest_count_invalid")
    return directory, payload


def _canonical_relative_path(value: Any) -> str:
    if not isinstance(value, str) or not value:
        raise BackupError("backup_restore_path_invalid")
    relative = PurePosixPath(value)
    if (
        relative.is_absolute()
        or relative.as_posix() != value
        or any(part in {"", ".", ".."} for part in relative.parts)
    ):
        raise BackupError("backup_restore_path_invalid")
    return value


def _validated_manifest_files(payload: dict[str, Any]) -> list[dict[str, Any]]:
    files = payload["files"]
    allowed_roles = BACKUP_SCHEMA_ROLES[payload["schema"]]
    role_counts: dict[str, int] = {}
    validated: list[dict[str, Any]] = []
    for item in files:
        if not isinstance(item, dict):
            raise BackupError("backup_manifest_file_invalid")
        role = item.get("role")
        if not isinstance(role, str) or role not in allowed_roles:
            raise BackupError("backup_manifest_role_invalid")
        archive_path = item.get("archive_path")
        if not isinstance(archive_path, str) or not archive_path:
            raise BackupError("backup_archive_path_invalid")
        size = item.get("size")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise BackupError("backup_manifest_size_invalid")
        checksum = item.get("sha256")
        if not isinstance(checksum, str) or not SHA256_HEX.fullmatch(checksum):
            raise BackupError("backup_manifest_hash_invalid")

        if role in SINGLETON_ARCHIVE_PATHS:
            if archive_path != SINGLETON_ARCHIVE_PATHS[role]:
                raise BackupError("backup_manifest_role_path_invalid")
            if item.get("relative_path", "") != "":
                raise BackupError("backup_restore_path_invalid")
        else:
            relative_path = _canonical_relative_path(item.get("relative_path"))
            expected = f"{REFERENCE_ARCHIVE_ROOTS[role]}/{relative_path}"
            if archive_path != expected:
                raise BackupError("backup_manifest_role_path_invalid")

        role_counts[role] = role_counts.get(role, 0) + 1
        if role in SINGLETON_ARCHIVE_PATHS and role_counts[role] > 1:
            raise BackupError("backup_manifest_role_duplicate")
        validated.append(item)

    if role_counts.get("database", 0) != 1:
        raise BackupError("backup_database_missing")
    return validated


def _manifest_restore_contract(
    payload: dict[str, Any],
    files: Iterable[dict[str, Any]],
) -> tuple[str, dict[str, bool]]:
    missing = payload.get("missing_referenced_files", 0)
    if isinstance(missing, bool) or not isinstance(missing, int) or missing < 0:
        raise BackupError("backup_manifest_completeness_invalid")
    expected_completeness = "complete" if missing == 0 else "incomplete"
    completeness = payload.get("completeness", expected_completeness)
    if completeness != expected_completeness:
        raise BackupError("backup_manifest_completeness_invalid")

    optional_roles = OPTIONAL_COMPONENT_ROLES[payload["schema"]]
    present_roles = {item["role"] for item in files}
    derived_presence = {
        role: role in present_roles for role in optional_roles
    }
    presence = payload.get("optional_component_presence", derived_presence)
    if (
        not isinstance(presence, dict)
        or set(presence) != set(optional_roles)
        or any(not isinstance(value, bool) for value in presence.values())
        or presence != derived_presence
    ):
        raise BackupError("backup_manifest_optional_presence_invalid")
    return completeness, dict(presence)


def _archive_file(directory: Path, archive_path: Any) -> Path:
    if not isinstance(archive_path, str) or not archive_path:
        raise BackupError("backup_archive_path_invalid")
    relative = PurePosixPath(archive_path)
    if relative.is_absolute() or ".." in relative.parts or "." in relative.parts:
        raise BackupError("backup_archive_path_invalid")
    candidate = directory.joinpath(*relative.parts)
    cursor = directory
    for part in relative.parts:
        cursor /= part
        if cursor.is_symlink():
            raise BackupError("backup_archive_path_invalid")
    try:
        resolved = candidate.resolve(strict=True)
    except FileNotFoundError as error:
        raise BackupError("backup_file_missing") from error
    if candidate.is_symlink() or directory not in resolved.parents:
        raise BackupError("backup_archive_path_invalid")
    if not stat.S_ISREG(resolved.stat().st_mode):
        raise BackupError("backup_file_not_regular")
    if stat.S_IMODE(resolved.stat().st_mode) != 0o600:
        raise BackupError("backup_file_not_owner_only")
    return resolved


def _verify_backup_context(
    paths: RuntimePaths,
    backup_id: str,
) -> tuple[Path, dict[str, Any], dict[str, Any]]:
    directory, payload = _load_manifest(paths, backup_id)
    files = _validated_manifest_files(payload)
    completeness, optional_presence = _manifest_restore_contract(payload, files)
    actual_files: set[str] = set()
    for path in directory.rglob("*"):
        if path.is_symlink():
            raise BackupError("backup_symlink_not_allowed")
        if path.is_dir() and stat.S_IMODE(path.stat().st_mode) != 0o700:
            raise BackupError("backup_directory_not_owner_only")
        if path.is_file():
            actual_files.add(path.relative_to(directory).as_posix())
    seen_paths: set[str] = set()
    database: Path | None = None
    total_bytes = 0
    listed_references: set[tuple[str, str]] = set()
    listed_normative_originals: dict[str, dict[str, Any]] = {}
    for item in files:
        archive_path = item.get("archive_path")
        if not isinstance(archive_path, str):
            raise BackupError("backup_archive_path_invalid")
        if archive_path in seen_paths:
            raise BackupError("backup_manifest_duplicate_path")
        seen_paths.add(archive_path)
        path = _archive_file(directory, archive_path)
        if path.stat().st_size != item.get("size"):
            raise BackupError("backup_size_mismatch")
        if _sha256(path) != item.get("sha256"):
            raise BackupError("backup_hash_mismatch")
        total_bytes += path.stat().st_size
        if item.get("role") == "database":
            if database is not None:
                raise BackupError("backup_database_duplicate")
            database = path
        if item.get("role") in {"snapshot", "normalized", "normative_original"}:
            relative_path = item.get("relative_path")
            if not isinstance(relative_path, str) or not relative_path:
                raise BackupError("backup_restore_path_invalid")
            listed_references.add((item["role"], relative_path))
            if item.get("role") == "normative_original":
                listed_normative_originals[relative_path] = item
    if database is None:
        raise BackupError("backup_database_missing")
    if actual_files != seen_paths | {"manifest.json"}:
        raise BackupError("backup_unexpected_file")
    if total_bytes != payload.get("total_bytes"):
        raise BackupError("backup_total_bytes_mismatch")
    facts = _database_facts(database)
    expected_references: set[tuple[str, str]] = set()
    for raw_path, normalized_path in facts.pop("snapshot_paths"):
        for role, raw, root in (
            ("snapshot", raw_path, paths.snapshots_root),
            ("normalized", normalized_path, paths.cache_root),
        ):
            path = Path(raw)
            if not path.is_absolute():
                raise BackupError("backup_database_reference_outside_allowlist")
            try:
                relative = path.relative_to(root).as_posix()
            except ValueError as error:
                raise BackupError("backup_database_reference_outside_allowlist") from error
            expected_references.add((role, relative))
    normative_original_paths = facts.pop("normative_original_paths")
    if payload["schema"] == BACKUP_SCHEMA_V1 and normative_original_paths:
        raise BackupError("backup_legacy_normative_originals_not_covered")
    if payload["schema"] == BACKUP_SCHEMA:
        for raw_path, expected_hash, expected_size in normative_original_paths:
            path = PurePosixPath(raw_path)
            if (
                path.is_absolute()
                or path.as_posix() != raw_path
                or len(path.parts) < 2
                or path.parts[0] != "normative-originals"
                or any(part in {"", ".", ".."} for part in path.parts)
            ):
                raise BackupError("backup_database_reference_outside_allowlist")
            relative = PurePosixPath(*path.parts[1:]).as_posix()
            expected_references.add(("normative_original", relative))
            listed = listed_normative_originals.get(relative)
            if listed is not None and (
                listed.get("sha256") != expected_hash
                or listed.get("size") != expected_size
            ):
                raise BackupError("backup_normative_original_metadata_mismatch")
    missing_references = expected_references - listed_references
    if listed_references - expected_references:
        raise BackupError("backup_manifest_unreferenced_file")
    if len(missing_references) != int(payload.get("missing_referenced_files", 0)):
        raise BackupError("backup_manifest_reference_coverage_mismatch")
    if facts["database_schema_version"] != payload.get("database_schema_version"):
        raise BackupError("backup_schema_version_mismatch")
    if facts["table_counts"] != payload.get("table_counts"):
        raise BackupError("backup_table_counts_mismatch")
    summary = {
        "backup_id": backup_id,
        "files_verified": len(files),
        "bytes_verified": total_bytes,
        "database_schema_version": facts["database_schema_version"],
        "database_integrity": "ok",
        "missing_referenced_files": int(payload.get("missing_referenced_files", 0)),
        "completeness": completeness,
        "optional_component_presence": optional_presence,
        "external_writes": 0,
        "upstream_write": False,
    }
    return directory, payload, summary


def verify_backup(paths: RuntimePaths, backup_id: str) -> dict[str, Any]:
    _, _, summary = _verify_backup_context(paths, backup_id)
    return summary


def _retention_datetime(value: Any) -> Optional[datetime]:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed


def _backup_kind(reason: Any) -> str:
    if isinstance(reason, str) and reason.startswith("pre_restore:"):
        return "pre_restore"
    if reason == "manual":
        return "manual"
    return "other"


def _retention_inventory(paths: RuntimePaths) -> tuple[list[dict[str, Any]], int]:
    root = backups_root(paths)
    if not root.exists():
        return [], 0
    if not root.is_dir() or root.is_symlink():
        raise BackupError("backup_root_invalid")
    items: list[dict[str, Any]] = []
    unmanaged = 0
    for entry in sorted(root.iterdir(), key=lambda item: item.name):
        if entry.name.startswith("."):
            unmanaged += 1
            continue
        if not BACKUP_ID.fullmatch(entry.name):
            unmanaged += 1
            continue
        try:
            _, payload = _load_manifest(paths, entry.name)
            created = _retention_datetime(payload.get("created_at"))
            total_bytes = payload.get("total_bytes")
            schema_version = payload.get("database_schema_version")
            valid_summary = (
                created is not None
                and isinstance(total_bytes, int)
                and not isinstance(total_bytes, bool)
                and total_bytes >= 0
                and isinstance(schema_version, int)
                and not isinstance(schema_version, bool)
                and schema_version >= 1
            )
            manifest = entry / "manifest.json"
            items.append(
                {
                    "backup_id": entry.name,
                    "created_at": payload.get("created_at") if created else "",
                    "created": created,
                    "backup_kind": _backup_kind(payload.get("reason")),
                    "completeness": payload.get("completeness") or "legacy",
                    "total_bytes": total_bytes if isinstance(total_bytes, int) else 0,
                    "database_schema_version": (
                        schema_version if isinstance(schema_version, int) else 0
                    ),
                    "manifest_hash": _sha256(manifest),
                    "inventory_state": "valid" if valid_summary else "invalid",
                    "error_code": "" if valid_summary else "backup_manifest_summary_invalid",
                }
            )
        except BackupError as error:
            items.append(
                {
                    "backup_id": entry.name,
                    "created_at": "",
                    "created": None,
                    "backup_kind": "unknown",
                    "completeness": "unknown",
                    "total_bytes": 0,
                    "database_schema_version": 0,
                    "manifest_hash": "",
                    "inventory_state": "invalid",
                    "error_code": error.code,
                }
            )
    return items, unmanaged


def _retention_policy_shape(policy: dict[str, Any]) -> dict[str, Any]:
    return {
        "status": policy["status"],
        "retain_all_days": int(policy["retain_all_days"]),
        "weekly_retention_weeks": int(policy["weekly_retention_weeks"]),
        "monthly_retention_months": int(policy["monthly_retention_months"]),
        "minimum_complete_backups": int(policy["minimum_complete_backups"]),
        "current_version": int(policy["current_version"]),
    }


def retention_plan(
    paths: RuntimePaths,
    policy: Optional[dict[str, Any]],
    *,
    generated_at: Optional[datetime] = None,
) -> dict[str, Any]:
    """Build a stable, non-destructive plan over owner-only backup manifests."""

    now = generated_at or datetime.now().astimezone()
    if now.tzinfo is None:
        raise ValueError("retention plan time must include a timezone")
    inventory, unmanaged = _retention_inventory(paths)
    action_by_id: dict[str, tuple[str, str]] = {}
    eligible = [
        item
        for item in inventory
        if item["inventory_state"] == "valid"
        and item["completeness"] == "complete"
        and item["backup_kind"] != "pre_restore"
    ]
    eligible.sort(key=lambda item: item["created"], reverse=True)

    if policy is None:
        for item in inventory:
            action_by_id[item["backup_id"]] = ("protect", "policy_not_configured")
        policy_shape: Optional[dict[str, Any]] = None
        plan_status = "blocked"
    else:
        policy_shape = _retention_policy_shape(policy)
        plan_status = "ready" if policy_shape["status"] == "manual_ready" else "draft"
        recovery_floor = {
            item["backup_id"]
            for item in eligible[: policy_shape["minimum_complete_backups"]]
        }
        weekly_buckets: set[str] = set()
        monthly_buckets: set[str] = set()
        weekly_end = policy_shape["retain_all_days"] + (
            policy_shape["weekly_retention_weeks"] * 7
        )
        for item in inventory:
            backup_id = item["backup_id"]
            if item["inventory_state"] != "valid":
                action_by_id[backup_id] = ("protect", "invalid_or_unreadable")
            elif item["backup_kind"] == "pre_restore":
                action_by_id[backup_id] = ("protect", "pre_restore_safety_backup")
            elif item["completeness"] != "complete":
                action_by_id[backup_id] = ("protect", "legacy_or_incomplete")
        for item in eligible:
            backup_id = item["backup_id"]
            created = item["created"]
            if backup_id in recovery_floor:
                action_by_id[backup_id] = ("protect", "minimum_recovery_floor")
            elif created is None:
                action_by_id[backup_id] = ("protect", "invalid_or_unreadable")
            else:
                age_days = max(0, (now - created.astimezone(now.tzinfo)).days)
                if age_days < policy_shape["retain_all_days"]:
                    action_by_id[backup_id] = ("retain", "recent_full_window")
                    continue
                if age_days < weekly_end:
                    bucket = created.strftime("%G-W%V")
                    if bucket not in weekly_buckets:
                        weekly_buckets.add(bucket)
                        action_by_id[backup_id] = ("retain", "weekly_restore_point")
                    else:
                        action_by_id[backup_id] = ("delete", "weekly_duplicate")
                    continue
                month_age = (now.year - created.year) * 12 + (now.month - created.month)
                if (
                    policy_shape["monthly_retention_months"] > 0
                    and month_age <= policy_shape["monthly_retention_months"]
                ):
                    bucket = created.strftime("%Y-%m")
                    if bucket not in monthly_buckets:
                        monthly_buckets.add(bucket)
                        action_by_id[backup_id] = ("retain", "monthly_restore_point")
                    else:
                        action_by_id[backup_id] = ("delete", "monthly_duplicate")
                else:
                    action_by_id[backup_id] = ("delete", "outside_retention_windows")

    public_items: list[dict[str, Any]] = []
    fingerprint_items: list[dict[str, Any]] = []
    for item in sorted(
        inventory,
        key=lambda value: (value["created_at"], value["backup_id"]),
        reverse=True,
    ):
        action, action_reason = action_by_id[item["backup_id"]]
        public_items.append(
            {
                "backup_id": item["backup_id"],
                "created_at": item["created_at"],
                "backup_kind": item["backup_kind"],
                "completeness": item["completeness"],
                "total_bytes": item["total_bytes"],
                "database_schema_version": item["database_schema_version"],
                "inventory_state": item["inventory_state"],
                "error_code": item["error_code"],
                "action": action,
                "action_reason": action_reason,
            }
        )
        fingerprint_items.append(
            {
                "backup_id": item["backup_id"],
                "manifest_hash": item["manifest_hash"],
                "action": action,
                "action_reason": action_reason,
            }
        )
    plan_payload = {
        "policy": policy_shape,
        "inventory": fingerprint_items,
        "unmanaged_entry_count": unmanaged,
    }
    plan_hash = hashlib.sha256(
        json.dumps(plan_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    delete_items = [item for item in public_items if item["action"] == "delete"]
    protected_items = [item for item in public_items if item["action"] == "protect"]
    retained_items = [item for item in public_items if item["action"] == "retain"]
    return {
        "status": plan_status,
        "generated_at": now.isoformat(timespec="seconds"),
        "plan_hash": plan_hash,
        "policy": policy_shape,
        "summary": {
            "backup_count": len(public_items),
            "total_bytes": sum(item["total_bytes"] for item in public_items),
            "protected_count": len(protected_items),
            "retained_count": len(retained_items),
            "delete_candidate_count": len(delete_items),
            "delete_candidate_bytes": sum(item["total_bytes"] for item in delete_items),
            "invalid_count": sum(
                item["inventory_state"] == "invalid" for item in public_items
            ),
            "unmanaged_entry_count": unmanaged,
        },
        "items": public_items,
        "boundary": {
            "automatic_prune": False,
            "web_delete_enabled": False,
            "pre_restore_backups_protected": True,
            "incomplete_backups_protected": True,
            "upstream_write": False,
            "external_write": False,
        },
    }


def prune_retention_plan(
    paths: RuntimePaths,
    plan: dict[str, Any],
) -> dict[str, Any]:
    """Verify every candidate first, then remove only the exact current plan set."""

    candidates = [item for item in plan["items"] if item["action"] == "delete"]
    for item in candidates:
        verified = verify_backup(paths, item["backup_id"])
        if verified.get("completeness") != "complete":
            raise BackupError("retention_candidate_not_complete")
    deleted_count = 0
    deleted_bytes = 0
    root = backups_root(paths)
    try:
        for item in candidates:
            directory = _validated_backup_directory(paths, item["backup_id"])
            _remove_tree_checked(directory, "retention_delete_failed")
            _fsync_directory(root)
            deleted_count += 1
            deleted_bytes += int(item["total_bytes"])
    except BackupError as error:
        error.context.update(
            {
                "backups_deleted": deleted_count,
                "bytes_deleted": deleted_bytes,
                "delete_candidate_count": len(candidates),
            }
        )
        raise
    return {
        "plan_hash": plan["plan_hash"],
        "delete_candidate_count": len(candidates),
        "backups_deleted": deleted_count,
        "bytes_deleted": deleted_bytes,
        "automatic_prune": False,
        "web_delete_enabled": False,
        "upstream_write": False,
        "external_writes": 0,
    }


def _restore_destination(paths: RuntimePaths, item: dict[str, Any], drill_root: Path | None) -> Path:
    base_private = drill_root / "private" if drill_root else paths.private_root
    role = item.get("role")
    relative_text = item.get("relative_path", "")
    relative = PurePosixPath(relative_text)
    if relative.is_absolute() or ".." in relative.parts:
        raise BackupError("backup_restore_path_invalid")
    if role == "database":
        return base_private / "compliance_watch.sqlite"
    if role == "structured_sources_manifest":
        return base_private / "structured-sources.v1.json"
    if role == "certification_intake":
        return (drill_root / "certification_intake.json") if drill_root else paths.private_root.parent / "certification_intake.json"
    if role == "normative_company_manifest":
        return base_private / "normative-company-sources.v1.json"
    if role == "snapshot":
        return (base_private / "snapshots").joinpath(*relative.parts)
    if role == "normalized":
        return (base_private / "normalized").joinpath(*relative.parts)
    if role == "normative_original":
        return (base_private / "normative-originals").joinpath(*relative.parts)
    raise BackupError("backup_restore_role_invalid")


def _ordered_restore_files(files: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(files, key=lambda item: RESTORE_ROLE_ORDER[item["role"]])


def _restore_files(
    paths: RuntimePaths,
    directory: Path,
    files: Iterable[dict[str, Any]],
    *,
    drill_root: Path | None,
) -> list[Path]:
    restored: list[Path] = []
    for item in _ordered_restore_files(files):
        source = _archive_file(directory, item.get("archive_path"))
        destination = _restore_destination(paths, item, drill_root)
        _copy_private(source, destination)
        if _sha256(destination) != item.get("sha256"):
            raise BackupError("backup_restore_hash_mismatch")
        restored.append(destination)
    return restored


def _materialize_restore(
    paths: RuntimePaths,
    directory: Path,
    payload: dict[str, Any],
    restore_root: Path,
) -> list[Path]:
    restored = _restore_files(
        paths,
        directory,
        payload["files"],
        drill_root=restore_root,
    )
    _harden_directories(restore_root)
    database = restore_root / "private" / "compliance_watch.sqlite"
    facts = _database_facts(database)
    if facts["database_schema_version"] != payload.get("database_schema_version"):
        raise BackupError("backup_restore_schema_version_mismatch")
    if facts["table_counts"] != payload.get("table_counts"):
        raise BackupError("backup_restore_table_counts_mismatch")
    return restored


def _remove_tree_checked(path: Path, error_code: str) -> None:
    try:
        shutil.rmtree(path)
    except OSError as error:
        raise BackupError(error_code) from error
    if path.exists():
        raise BackupError(error_code)


def _cleanup_after_failure(
    path: Path,
    original: Exception,
    cleanup_error_code: str,
) -> Exception:
    if not path.exists() and not path.is_symlink():
        return original
    try:
        _remove_tree_checked(path, cleanup_error_code)
    except BackupError as cleanup_error:
        if isinstance(original, BackupError):
            failure = original
        else:
            failure = BackupError(
                "backup_operation_failed",
                {"original_error_type": type(original).__name__},
            )
        codes = failure.context.setdefault("cleanup_error_codes", [])
        if isinstance(codes, list):
            codes.append(cleanup_error.code)
        return failure
    return original


def restore_drill(paths: RuntimePaths, backup_id: str) -> dict[str, Any]:
    directory, payload, verified = _verify_backup_context(paths, backup_id)
    if verified["completeness"] != "complete":
        raise BackupError("backup_incomplete_not_restorable")
    root = backups_root(paths)
    drill = Path(tempfile.mkdtemp(prefix=".restore-drill.", dir=root))
    os.chmod(drill, 0o700)
    try:
        restored = _materialize_restore(paths, directory, payload, drill)
        result = {
            **verified,
            "files_restored": len(restored),
            "restored_to_live": False,
        }
    except Exception as error:
        failure = _cleanup_after_failure(
            drill,
            error,
            "backup_restore_drill_cleanup_failed",
        )
        if failure is error:
            raise
        raise failure from error
    _remove_tree_checked(drill, "backup_restore_drill_cleanup_failed")
    return result


def _live_restore_root(paths: RuntimePaths, role: str) -> Path:
    return paths.private_root.parent if role == "certification_intake" else paths.private_root


def _prepare_live_destination(paths: RuntimePaths, item: dict[str, Any]) -> Path:
    destination = _restore_destination(paths, item, drill_root=None)
    root = _live_restore_root(paths, item["role"])
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        relative_parent = destination.parent.relative_to(root)
    except ValueError as error:
        raise BackupError("backup_restore_path_invalid") from error

    cursor = root
    for part in ("", *relative_parent.parts):
        if part:
            cursor /= part
        if cursor.is_symlink():
            raise BackupError("backup_live_destination_symlink")
        if cursor.exists() and not cursor.is_dir():
            raise BackupError("backup_live_destination_parent_invalid")
        cursor.mkdir(exist_ok=True, mode=0o700)
        os.chmod(cursor, 0o700)

    if destination.is_symlink():
        raise BackupError("backup_live_destination_symlink")
    if destination.exists():
        if not stat.S_ISREG(destination.stat().st_mode):
            raise BackupError("backup_live_destination_not_regular")
        if stat.S_IMODE(destination.stat().st_mode) & 0o077:
            raise BackupError("backup_live_destination_not_owner_only")
    return destination


def _publish_staged_restore(
    paths: RuntimePaths,
    payload: dict[str, Any],
    workspace: Path,
) -> dict[str, int]:
    stage = workspace / "stage"
    rollback_root = workspace / "rollback"
    _private_directory(rollback_root)
    _, optional_presence = _manifest_restore_contract(payload, payload["files"])
    actions: list[tuple[dict[str, Any], Path | None]] = [
        (item, _restore_destination(paths, item, drill_root=stage))
        for item in payload["files"]
    ]
    actions.extend(
        ({"role": role, "relative_path": ""}, None)
        for role, present in optional_presence.items()
        if not present
    )
    actions.sort(key=lambda action: RESTORE_ROLE_ORDER[action[0]["role"]])

    records: list[tuple[dict[str, Any], Path | None, Path, Path, bool]] = []
    unchanged = 0
    for index, (item, source) in enumerate(actions):
        destination = _prepare_live_destination(paths, item)
        existed = destination.exists()
        if source is None and not existed:
            unchanged += 1
            continue
        if (
            source is not None
            and existed
            and destination.stat().st_size == item["size"]
            and _sha256(destination) == item["sha256"]
        ):
            unchanged += 1
            continue
        rollback = rollback_root / f"{index:04d}.previous"
        if existed:
            _copy_private(destination, rollback)
        records.append((item, source, destination, rollback, existed))

    published: list[tuple[dict[str, Any], Path | None, Path, Path, bool]] = []
    copied = 0
    removed = 0
    try:
        for item, source, destination, rollback, existed in records:
            if item["role"] == "database":
                for suffix in ("-wal", "-shm"):
                    sidecar = Path(str(paths.database) + suffix)
                    if sidecar.is_symlink():
                        raise BackupError("backup_live_destination_symlink")
                    if sidecar.exists():
                        sidecar.unlink()
            published.append((item, source, destination, rollback, existed))
            if source is None:
                destination.unlink()
                removed += 1
            else:
                _copy_private(source, destination)
                copied += 1

        facts = _database_facts(paths.database)
        if facts["database_schema_version"] != payload.get("database_schema_version"):
            raise BackupError("backup_restore_schema_version_mismatch")
        if facts["table_counts"] != payload.get("table_counts"):
            raise BackupError("backup_restore_table_counts_mismatch")
    except Exception as error:
        rollback_failed = False
        for _, _, destination, rollback, existed in reversed(published):
            try:
                if existed:
                    _copy_private(rollback, destination)
                elif destination.exists() or destination.is_symlink():
                    destination.unlink()
            except Exception:
                rollback_failed = True
        if rollback_failed:
            raise BackupError("backup_restore_rollback_failed") from error
        if isinstance(error, BackupError):
            raise
        raise BackupError("backup_restore_publish_failed") from error
    return {
        "files_restored": copied,
        "files_removed": removed,
        "files_unchanged": unchanged,
    }


def _checkpoint_live_database(path: Path) -> None:
    try:
        connection = sqlite3.connect(path, timeout=1)
        busy, _, _ = connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        if busy:
            raise BackupError("offline_restore_database_busy")
    except sqlite3.Error as error:
        raise BackupError("offline_restore_checkpoint_failed") from error
    finally:
        if "connection" in locals():
            connection.close()


def restore_backup(
    paths: RuntimePaths,
    backup_id: str,
    *,
    confirm_offline_restore: bool,
) -> dict[str, Any]:
    if not confirm_offline_restore:
        raise BackupError("offline_restore_confirmation_required")
    directory, payload, verified = _verify_backup_context(paths, backup_id)
    if verified["completeness"] != "complete":
        raise BackupError("backup_incomplete_not_restorable")
    available_versions = [
        int(path.name[:3])
        for path in (paths.root / "migrations").glob("[0-9][0-9][0-9]_*.sql")
    ]
    if not available_versions or payload["database_schema_version"] > max(available_versions):
        raise BackupError("backup_schema_version_not_supported")

    workspace = Path(
        tempfile.mkdtemp(prefix=".restore-live.", dir=backups_root(paths))
    )
    os.chmod(workspace, 0o700)
    try:
        staged = _materialize_restore(
            paths,
            directory,
            payload,
            workspace / "stage",
        )
    except Exception as error:
        failure = _cleanup_after_failure(
            workspace,
            error,
            "backup_restore_cleanup_failed",
        )
        if failure is error:
            raise
        raise failure from error

    safety: dict[str, Any] = {"backup_id": ""}
    safety_status = "unavailable"
    safety_missing_references = 0
    live_state = "healthy"
    try:
        safety = create_backup(
            paths,
            reason=f"pre_restore:{backup_id}",
            allow_missing_referenced=True,
        )
        safety_missing_references = safety["missing_referenced_files"]
        safety_status = (
            "created" if safety["completeness"] == "complete" else "incomplete"
        )
    except BackupError as error:
        if error.code == "backup_database_missing":
            live_state = "missing"
        elif error.code == "backup_database_unreadable":
            live_state = "unreadable"
        else:
            failure = _cleanup_after_failure(
                workspace,
                error,
                "backup_restore_cleanup_failed",
            )
            if failure is error:
                raise
            raise failure from error
    if paths.database.is_file():
        try:
            _checkpoint_live_database(paths.database)
        except BackupError as error:
            unreadable_database_replacement = (
                live_state == "unreadable"
                and error.code == "offline_restore_checkpoint_failed"
            )
            if not unreadable_database_replacement:
                failure = _cleanup_after_failure(
                    workspace,
                    error,
                    "backup_restore_cleanup_failed",
                )
                if failure is error:
                    raise
                raise failure from error
    try:
        publish = _publish_staged_restore(paths, payload, workspace)
        result = {
            **verified,
            **publish,
            "files_staged": len(staged),
            "restored_to_live": True,
            "safety_backup_id": safety["backup_id"],
            "safety_backup_status": safety_status,
            "safety_backup_missing_referenced_files": safety_missing_references,
        }
    except Exception as error:
        context = {
            "safety_backup_id": safety["backup_id"],
            "safety_backup_status": safety_status,
            "safety_backup_missing_referenced_files": safety_missing_references,
        }
        if isinstance(error, BackupError):
            error.context.update(context)
            failure: Exception = error
        else:
            failure = BackupError("backup_restore_publish_failed", context)
        failure = _cleanup_after_failure(
            workspace,
            failure,
            "backup_restore_cleanup_failed",
        )
        if failure is error:
            raise
        raise failure from error
    try:
        _remove_tree_checked(workspace, "backup_restore_cleanup_failed")
    except BackupError as error:
        error.context.update(result)
        error.context["cleanup_status"] = "failed"
        raise
    result["cleanup_status"] = "success"
    return result
