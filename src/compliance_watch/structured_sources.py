"""Private structured-source registry import and version contract."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlunsplit

from .security import host_matches, redact, stable_id, validate_https_shape
from .storage import Database, json_dump, json_load


MANIFEST_SCHEMA = "compliance-watch-structured-sources/v1"
SOURCE_KEY = re.compile(r"^[a-z0-9][a-z0-9_-]{2,63}$")
SOURCE_ARCHETYPES = {
    "project_plan_risk",
    "product_sample_baseline",
    "regulation_market",
    "test_checklist_evidence",
    "report_certificate_delivery",
    "institution_resource",
    "navigation_process_experience",
}
SOURCE_KINDS = {"bitable", "sheet", "wiki"}
HEALTH_STATUSES = {"healthy", "partial", "degraded", "unavailable"}
COVERAGE_STATUSES = {"metadata_only", "schema_verified", "records_sampled"}
FIELD_SNAPSHOT_STATUSES = {"screen_observed", "api_verified", "unavailable"}
SOURCE_FIELDS = {
    "source_key",
    "display_name",
    "source_archetype",
    "source_kind",
    "source_url",
    "locator",
    "observed_at",
    "source_modified_at",
    "source_revision",
    "schema_version",
    "mapping_version",
    "coverage_summary",
    "normalized_fields",
    "original_field_map",
    "target_object_types",
    "blocked_confirmations",
    "health_status",
    "coverage_status",
    "field_snapshot_status",
    "privacy_level",
    "observed_field_schema",
    "verification",
}


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="microseconds")


def _text(
    value: Any,
    field: str,
    *,
    min_length: int = 1,
    max_length: int = 1000,
    allow_empty: bool = False,
) -> str:
    if not isinstance(value, str):
        raise ValueError(f"structured_source_{field}_must_be_text")
    text = value.strip()
    if not text and allow_empty:
        return ""
    if not min_length <= len(text) <= max_length:
        raise ValueError(f"structured_source_{field}_length_invalid")
    if redact(text) != text:
        raise ValueError(f"structured_source_{field}_contains_credential_shape")
    return text


def _choice(value: Any, field: str, allowed: set[str]) -> str:
    text = _text(value, field, max_length=80)
    if text not in allowed:
        raise ValueError(f"structured_source_{field}_unsupported")
    return text


def _timestamp(value: Any, field: str, *, allow_empty: bool = False) -> str:
    text = _text(value, field, max_length=80, allow_empty=allow_empty)
    if not text:
        return ""
    try:
        datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"structured_source_{field}_must_be_iso8601") from error
    return text


def _string_list(value: Any, field: str, *, max_items: int = 40) -> list[str]:
    if not isinstance(value, list) or len(value) > max_items:
        raise ValueError(f"structured_source_{field}_must_be_bounded_list")
    items: list[str] = []
    for item in value:
        text = _text(item, field, max_length=160)
        if text not in items:
            items.append(text)
    return items


def _field_map(value: Any) -> dict[str, list[str]]:
    if not isinstance(value, dict) or len(value) > 100:
        raise ValueError("structured_source_original_field_map_must_be_object")
    result: dict[str, list[str]] = {}
    for key, targets in value.items():
        source_field = _text(key, "original_field_name", max_length=160)
        result[source_field] = _string_list(targets, "mapped_field", max_items=20)
    return result


def _observed_field_schema(value: Any) -> list[dict[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > 100:
        raise ValueError("structured_source_observed_field_schema_must_be_bounded_list")
    result: list[dict[str, Any]] = []
    names: set[str] = set()
    allowed = {"name", "position", "field_type", "multiple"}
    for item in value:
        if not isinstance(item, dict) or set(item) != allowed:
            raise ValueError("structured_source_observed_field_schema_entry_invalid")
        name = _text(item.get("name"), "observed_field_name", max_length=160)
        if name in names:
            raise ValueError("structured_source_observed_field_schema_duplicate_name")
        names.add(name)
        position = item.get("position")
        if not isinstance(position, int) or isinstance(position, bool) or not 0 <= position <= 9999:
            raise ValueError("structured_source_observed_field_position_invalid")
        multiple = item.get("multiple")
        if not isinstance(multiple, bool):
            raise ValueError("structured_source_observed_field_multiple_invalid")
        result.append(
            {
                "name": name,
                "position": position,
                "field_type": _text(
                    item.get("field_type"), "observed_field_type", max_length=80
                ),
                "multiple": multiple,
            }
        )
    return result


def _sample_shape(value: Any) -> dict[str, Any]:
    allowed = {
        "sampled",
        "sample_rows",
        "non_empty_field_count",
        "truncated",
        "header_row",
    }
    if not isinstance(value, dict) or set(value) != allowed:
        raise ValueError("structured_source_sample_shape_invalid")
    if not isinstance(value.get("sampled"), bool) or not isinstance(
        value.get("truncated"), bool
    ):
        raise ValueError("structured_source_sample_shape_flag_invalid")
    result = {
        "sampled": value["sampled"],
        "truncated": value["truncated"],
    }
    for field, maximum in (
        ("sample_rows", 10),
        ("non_empty_field_count", 100),
        ("header_row", 10000),
    ):
        number = value.get(field)
        if not isinstance(number, int) or isinstance(number, bool) or not 0 <= number <= maximum:
            raise ValueError(f"structured_source_{field}_invalid")
        result[field] = number
    return result


def _verification(value: Any) -> dict[str, Any]:
    if value in (None, {}):
        return {}
    allowed = {
        "resolved_object_type",
        "upstream_revision",
        "schema_fingerprint",
        "sample_shape",
        "cli_version",
        "verified_at",
    }
    if not isinstance(value, dict) or set(value) != allowed:
        raise ValueError("structured_source_verification_invalid")
    fingerprint = _text(
        value.get("schema_fingerprint"), "schema_fingerprint", max_length=64
    )
    if not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
        raise ValueError("structured_source_schema_fingerprint_invalid")
    return {
        "resolved_object_type": _choice(
            value.get("resolved_object_type"),
            "resolved_object_type",
            {"sheet", "bitable"},
        ),
        "upstream_revision": _text(
            value.get("upstream_revision"), "upstream_revision", max_length=160
        ),
        "schema_fingerprint": fingerprint,
        "sample_shape": _sample_shape(value.get("sample_shape")),
        "cli_version": _text(value.get("cli_version"), "cli_version", max_length=40),
        "verified_at": _timestamp(value.get("verified_at"), "verified_at"),
    }


def _locator(value: Any) -> dict[str, str]:
    if not isinstance(value, dict) or len(value) > 12:
        raise ValueError("structured_source_locator_must_be_object")
    result: dict[str, str] = {}
    for key, item in value.items():
        locator_key = _text(key, "locator_key", max_length=80)
        result[locator_key] = _text(item, "locator_value", max_length=240)
    return result


def _source_url(value: Any) -> str:
    raw = _text(value, "source_url", max_length=2048)
    parsed = validate_https_shape(raw)
    hostname = parsed.hostname.rstrip(".").lower()
    if not host_matches(hostname, "feishu.cn"):
        raise ValueError("structured_source_host_not_allowed")
    return urlunsplit(("https", parsed.netloc.lower(), parsed.path or "/", parsed.query, ""))


def _validate_source(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError("structured_source_entry_must_be_object")
    unknown = set(value) - SOURCE_FIELDS
    if unknown:
        raise ValueError("structured_source_entry_has_unknown_fields")
    source_key = _text(value.get("source_key"), "source_key", max_length=64)
    if not SOURCE_KEY.fullmatch(source_key):
        raise ValueError("structured_source_key_invalid")
    privacy_level = _choice(
        value.get("privacy_level", "private"),
        "privacy_level",
        {"private", "restricted"},
    )
    return {
        "source_key": source_key,
        "display_name": _text(value.get("display_name"), "display_name", max_length=240),
        "source_archetype": _choice(
            value.get("source_archetype"), "source_archetype", SOURCE_ARCHETYPES
        ),
        "source_kind": _choice(value.get("source_kind"), "source_kind", SOURCE_KINDS),
        "source_url": _source_url(value.get("source_url")),
        "locator": _locator(value.get("locator", {})),
        "observed_at": _timestamp(value.get("observed_at"), "observed_at"),
        "source_modified_at": _timestamp(
            value.get("source_modified_at", ""), "source_modified_at", allow_empty=True
        ),
        "source_revision": _text(
            value.get("source_revision", "unavailable"), "source_revision", max_length=160
        ),
        "schema_version": _text(value.get("schema_version"), "schema_version", max_length=80),
        "mapping_version": _text(value.get("mapping_version"), "mapping_version", max_length=80),
        "coverage_summary": _text(
            value.get("coverage_summary"), "coverage_summary", max_length=1000
        ),
        "normalized_fields": _string_list(
            value.get("normalized_fields", []), "normalized_fields"
        ),
        "original_field_map": _field_map(value.get("original_field_map", {})),
        "target_object_types": _string_list(
            value.get("target_object_types", []), "target_object_types"
        ),
        "blocked_confirmations": _string_list(
            value.get("blocked_confirmations", []), "blocked_confirmations"
        ),
        "health_status": _choice(
            value.get("health_status"), "health_status", HEALTH_STATUSES
        ),
        "coverage_status": _choice(
            value.get("coverage_status"), "coverage_status", COVERAGE_STATUSES
        ),
        "field_snapshot_status": _choice(
            value.get("field_snapshot_status"),
            "field_snapshot_status",
            FIELD_SNAPSHOT_STATUSES,
        ),
        "privacy_level": privacy_level,
        "observed_field_schema": _observed_field_schema(
            value.get("observed_field_schema", [])
        ),
        "verification": _verification(value.get("verification", {})),
    }


def load_manifest(path: Path) -> list[dict[str, Any]]:
    if path.is_symlink() or not path.is_file() or not stat.S_ISREG(path.stat().st_mode):
        raise FileNotFoundError("structured_source_manifest_not_found")
    os.chmod(path, 0o600)
    if path.stat().st_size > 1024 * 1024:
        raise ValueError("structured_source_manifest_too_large")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError("structured_source_manifest_invalid_json") from error
    if not isinstance(payload, dict) or payload.get("schema") != MANIFEST_SCHEMA:
        raise ValueError("structured_source_manifest_schema_unsupported")
    values = payload.get("sources")
    if not isinstance(values, list) or not 1 <= len(values) <= 100:
        raise ValueError("structured_source_manifest_sources_invalid")
    sources = [_validate_source(value) for value in values]
    keys = [source["source_key"] for source in sources]
    if len(keys) != len(set(keys)):
        raise ValueError("structured_source_manifest_duplicate_key")
    return sources


def _version_content(source: dict[str, Any]) -> dict[str, Any]:
    content = {
        key: source[key]
        for key in (
            "display_name",
            "source_archetype",
            "source_kind",
            "source_url",
            "locator",
            "source_revision",
            "schema_version",
            "mapping_version",
            "coverage_summary",
            "normalized_fields",
            "original_field_map",
            "target_object_types",
            "blocked_confirmations",
            "health_status",
            "coverage_status",
            "field_snapshot_status",
            "privacy_level",
        )
    }
    # Preserve v1 content hashes for sources that have not reached API field
    # verification; a capability upgrade must not manufacture 12 fake changes.
    if source["observed_field_schema"]:
        content["observed_field_schema"] = source["observed_field_schema"]
    return content


def _audit_view(source: dict[str, Any], version_no: int) -> dict[str, Any]:
    return {
        "source_key": source.get("source_key", ""),
        "source_archetype": source.get("source_archetype", ""),
        "source_kind": source.get("source_kind", ""),
        "health_status": source.get("health_status", ""),
        "coverage_status": source.get("coverage_status", ""),
        "field_snapshot_status": source.get("field_snapshot_status", ""),
        "schema_version": source.get("schema_version", ""),
        "mapping_version": source.get("mapping_version", ""),
        "version_no": version_no,
    }


def _insert_field_snapshot(
    database: Database,
    connection: Any,
    source: dict[str, Any],
    source_id: str,
    version_no: int,
    created_at: str,
) -> bool:
    verification = source.get("verification") or {}
    if not verification:
        return False
    snapshot_id = stable_id(
        "cwstructsnap",
        source_id,
        version_no,
        verification["upstream_revision"],
        verification["schema_fingerprint"],
        json_dump(verification["sample_shape"]),
    )
    sample_shape_json = json_dump(verification["sample_shape"])
    existing = connection.execute(
        """
        SELECT 1 FROM structured_source_field_snapshots
        WHERE source_id=? AND source_version_no=? AND upstream_revision=?
          AND schema_fingerprint=? AND sample_shape_json=?
        """,
        (
            source_id,
            version_no,
            verification["upstream_revision"],
            verification["schema_fingerprint"],
            sample_shape_json,
        ),
    ).fetchone()
    if existing:
        return False
    connection.execute(
        """
        INSERT INTO structured_source_field_snapshots(
            snapshot_id,source_id,source_version_no,resolved_object_type,
            upstream_revision,schema_fingerprint,field_schema_json,sample_shape_json,
            cli_version,verified_at,created_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
        """,
        (
            snapshot_id,
            source_id,
            version_no,
            verification["resolved_object_type"],
            verification["upstream_revision"],
            verification["schema_fingerprint"],
            json_dump(source["observed_field_schema"]),
            sample_shape_json,
            verification["cli_version"],
            verification["verified_at"],
            created_at,
        ),
    )
    database.audit(
        stable_id("cwaudit", "structured_source_field_snapshot", snapshot_id),
        "structured_source_api_verified",
        "local_read_only_connector",
        "structured_source",
        source_id,
        {},
        {
            "source_version_no": version_no,
            "resolved_object_type": verification["resolved_object_type"],
            "schema_fingerprint": verification["schema_fingerprint"],
            "field_count": len(source["observed_field_schema"]),
            "sampled": bool(verification["sample_shape"].get("sampled")),
        },
        {
            "cli_version": verification["cli_version"],
            "external_write": False,
            "upstream_write": False,
            "business_values_persisted": False,
        },
        connection=connection,
    )
    return True


def import_manifest(database: Database, path: Path) -> dict[str, Any]:
    sources = load_manifest(path)
    counts = {
        "seen": len(sources),
        "created": 0,
        "versioned": 0,
        "unchanged": 0,
        "field_snapshots_created": 0,
        "field_snapshots_unchanged": 0,
    }
    imported_at = now_iso()
    with database.transaction() as connection:
        for source in sources:
            source_id = stable_id("cwstruct", source["source_key"])
            content = _version_content(source)
            content_hash = hashlib.sha256(json_dump(content).encode("utf-8")).hexdigest()
            existing = connection.execute(
                "SELECT * FROM structured_source_registry WHERE source_key=?",
                (source["source_key"],),
            ).fetchone()
            before = dict(existing) if existing else {}
            before_audit: dict[str, Any] = {}
            if existing:
                current = connection.execute(
                    """
                    SELECT content_hash,source_revision,schema_version,mapping_version
                    FROM structured_source_versions
                    WHERE source_id=? AND version_no=?
                    """,
                    (source_id, existing["current_version"]),
                ).fetchone()
                before_audit = _audit_view(
                    {**before, **dict(current or {})}, int(existing["current_version"])
                )
                if current and current["content_hash"] == content_hash:
                    counts["unchanged"] += 1
                    version_no = int(existing["current_version"])
                    connection.execute(
                        """
                        UPDATE structured_source_registry
                        SET latest_observed_at=?,latest_source_modified_at=?,updated_at=?
                        WHERE source_id=?
                        """,
                        (
                            source["observed_at"],
                            source["source_modified_at"],
                            imported_at,
                            source_id,
                        ),
                    )
                    changed = False
                else:
                    version_no = int(existing["current_version"]) + 1
                    counts["versioned"] += 1
                    changed = True
            else:
                version_no = 1
                counts["created"] += 1
                changed = True

            if changed:
                values = (
                    source_id,
                    source["source_key"],
                    source["display_name"],
                    source["source_archetype"],
                    source["source_kind"],
                    source["source_url"],
                    source["privacy_level"],
                    source["health_status"],
                    source["coverage_status"],
                    source["field_snapshot_status"],
                    version_no,
                    source["observed_at"],
                    source["source_modified_at"],
                    imported_at,
                    imported_at,
                )
                connection.execute(
                    """
                    INSERT INTO structured_source_registry(
                        source_id,source_key,display_name,source_archetype,source_kind,source_url,
                        privacy_level,health_status,coverage_status,field_snapshot_status,
                        current_version,latest_observed_at,latest_source_modified_at,created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(source_key) DO UPDATE SET
                        display_name=excluded.display_name,
                        source_archetype=excluded.source_archetype,
                        source_kind=excluded.source_kind,
                        source_url=excluded.source_url,
                        privacy_level=excluded.privacy_level,
                        health_status=excluded.health_status,
                        coverage_status=excluded.coverage_status,
                        field_snapshot_status=excluded.field_snapshot_status,
                        current_version=excluded.current_version,
                        latest_observed_at=excluded.latest_observed_at,
                        latest_source_modified_at=excluded.latest_source_modified_at,
                        updated_at=excluded.updated_at
                    """,
                    values,
                )
                version_id = stable_id("cwstructv", source_id, version_no, content_hash)
                connection.execute(
                    """
                    INSERT INTO structured_source_versions(
                        version_id,source_id,version_no,source_revision,schema_version,mapping_version,
                        source_locator_json,coverage_summary,normalized_fields_json,
                        original_field_map_json,target_object_types_json,blocked_confirmations_json,
                        content_hash,observed_at,source_modified_at,health_status,coverage_status,
                        field_snapshot_status,created_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        version_id,
                        source_id,
                        version_no,
                        source["source_revision"],
                        source["schema_version"],
                        source["mapping_version"],
                        json_dump({"url": source["source_url"], **source["locator"]}),
                        source["coverage_summary"],
                        json_dump(source["normalized_fields"]),
                        json_dump(source["original_field_map"]),
                        json_dump(source["target_object_types"]),
                        json_dump(source["blocked_confirmations"]),
                        content_hash,
                        source["observed_at"],
                        source["source_modified_at"],
                        source["health_status"],
                        source["coverage_status"],
                        source["field_snapshot_status"],
                        imported_at,
                    ),
                )
                after = _audit_view(source, version_no)
                database.audit(
                    stable_id("cwaudit", "structured_source", source_id, version_no),
                    "structured_source_registered"
                    if version_no == 1
                    else "structured_source_versioned",
                    "local_registry_import",
                    "structured_source",
                    source_id,
                    before_audit,
                    after,
                    {
                        "manifest_schema": MANIFEST_SCHEMA,
                        "content_hash": content_hash,
                        "external_write": False,
                        "upstream_write": False,
                    },
                    connection=connection,
                )

            if source.get("verification"):
                if _insert_field_snapshot(
                    database, connection, source, source_id, version_no, imported_at
                ):
                    counts["field_snapshots_created"] += 1
                else:
                    counts["field_snapshots_unchanged"] += 1
    return {
        **counts,
        "manifest_schema": MANIFEST_SCHEMA,
        "external_write": False,
        "upstream_write": False,
    }


def decode_version(row: dict[str, Any]) -> dict[str, Any]:
    result = dict(row)
    for source, target, default in (
        ("source_locator_json", "source_locator", {}),
        ("normalized_fields_json", "normalized_fields", []),
        ("original_field_map_json", "original_field_map", {}),
        ("target_object_types_json", "target_object_types", []),
        ("blocked_confirmations_json", "blocked_confirmations", []),
    ):
        result[target] = json_load(result.pop(source), default)
    result["observed_field_count"] = len(result["original_field_map"])
    result["confirmed_mapping_count"] = sum(
        1 for targets in result["original_field_map"].values() if targets
    )
    return result
