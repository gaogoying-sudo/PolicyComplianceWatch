"""Bounded, read-only verification for allowlisted Feishu structured sources.

Only the owner-only manifest can select a source. The adapter invokes a fixed
set of lark-cli commands with ``--as user`` and never persists record values,
document bodies, source tokens, or CLI error messages.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Optional
from urllib.parse import parse_qs, urlsplit

from .security import redact, safe_excerpt, stable_id
from .storage import Database, json_dump
from .structured_sources import MANIFEST_SCHEMA, import_manifest, load_manifest, now_iso


DEFAULT_LARK_CLI = Path("/Users/kaf/.hermes/node/bin/lark-cli")
TOKEN = re.compile(r"^[A-Za-z0-9_-]{4,128}$")
VERSION = re.compile(r"\b(\d+\.\d+\.\d+)\b")
MAX_OUTPUT_BYTES = 2 * 1024 * 1024
MAX_FIELDS = 100
MAX_SHEETS = 100
MAX_PREVIEW_FIELDS = 8
MAX_PREVIEW_RECORDS = 20
MAX_CHECKLIST_ROWS = 100
# Header detection examines at most 10 rows and samples only the following row.
# Reading beyond row 11 would expose business cells to the process without
# improving the persisted field contract.
SHEET_READ_RANGE = "A1:AZ11"
# Read one extra data row so the fixed 100-item contract can fail closed when
# the sheet grows past the supported browsing window.  Column H is a schema
# sentinel: the supported business contract is exactly A:G, so a newly added
# eighth header or value must stop browsing until the source is reviewed.
CHECKLIST_READ_RANGE = f"A1:H{MAX_CHECKLIST_ROWS + 2}"


class LarkReadError(RuntimeError):
    """A deliberately low-detail error safe for private aggregate receipts."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _regular_executable(path: Path) -> Path:
    try:
        resolved = path.expanduser().resolve(strict=True)
    except (FileNotFoundError, RuntimeError) as error:
        raise LarkReadError("lark_cli_not_found") from error
    mode = resolved.stat().st_mode
    if not stat.S_ISREG(mode) or not os.access(resolved, os.X_OK):
        raise LarkReadError("lark_cli_not_executable")
    return path.expanduser()


def _extract_json(raw: str) -> dict[str, Any]:
    if len(raw.encode("utf-8", errors="ignore")) > MAX_OUTPUT_BYTES:
        raise LarkReadError("lark_cli_output_too_large")
    start = raw.find("{")
    if start < 0:
        raise LarkReadError("lark_cli_json_missing")
    try:
        payload = json.loads(raw[start:])
    except json.JSONDecodeError as error:
        raise LarkReadError("lark_cli_json_invalid") from error
    if not isinstance(payload, dict):
        raise LarkReadError("lark_cli_json_invalid")
    return payload


def _token(value: Any, error_code: str) -> str:
    text = str(value or "").strip()
    if not TOKEN.fullmatch(text):
        raise LarkReadError(error_code)
    return text


def _single_query_value(query: dict[str, list[str]], key: str) -> str:
    values = query.get(key, [])
    if not values:
        return ""
    if len(values) != 1:
        raise LarkReadError(f"structured_source_{key}_ambiguous")
    return _token(values[0], f"structured_source_{key}_invalid")


def _safe_field_name(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    text = re.sub(r"\s+", " ", value).strip()
    if not text or len(text) > 160 or redact(text) != text:
        return ""
    return text


def _schema_fingerprint(fields: list[dict[str, Any]]) -> str:
    return hashlib.sha256(json_dump(fields).encode("utf-8")).hexdigest()


def _canonical_field_schema(
    fields: list[dict[str, Any]], object_type: str
) -> list[dict[str, Any]]:
    result = [dict(field) for field in fields]
    if object_type == "bitable":
        result.sort(key=lambda field: str(field.get("name") or "").casefold())
        for position, field in enumerate(result):
            field["position"] = position
    return result


def _schema_semantically_changed(
    previous: list[dict[str, Any]],
    current: list[dict[str, Any]],
    object_type: str,
) -> bool:
    if object_type != "bitable":
        return previous != current

    def contract(fields: list[dict[str, Any]]) -> list[tuple[str, str, bool]]:
        return sorted(
            (
                str(field.get("name") or ""),
                str(field.get("field_type") or ""),
                bool(field.get("multiple")),
            )
            for field in fields
        )

    # Bitable's list-fields response does not promise a stable display order.
    # Column ordering is therefore not a mapping-contract change.
    return contract(previous) != contract(current)


def _next_mapping_version(current: str, *, schema_changed: bool) -> str:
    if current.startswith("api-verified-v") and not schema_changed:
        return current
    match = re.search(r"(\d+)$", current)
    version = int(match.group(1)) if match else 1
    return f"api-verified-v{version + 1}"


def _without_current_field_contract(
    source: dict[str, Any],
    *,
    observed_at: str,
    health_status: str,
    field_snapshot_status: str,
    coverage_summary: str,
) -> dict[str, Any]:
    """Return a fail-closed current state while immutable history stays intact."""

    next_source = dict(source)
    next_source.update(
        {
            "observed_at": observed_at,
            "source_revision": "unavailable",
            "schema_version": "screen-observed-v1",
            "mapping_version": "v1",
            "coverage_summary": coverage_summary,
            "original_field_map": {},
            "observed_field_schema": [],
            "health_status": health_status,
            "coverage_status": "metadata_only",
            "field_snapshot_status": field_snapshot_status,
            "verification": {},
        }
    )
    return next_source


def write_manifest_atomic(path: Path, sources: list[dict[str, Any]]) -> None:
    """Replace the owner-only structured-source manifest after full validation."""

    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    payload = {"schema": MANIFEST_SCHEMA, "sources": sources}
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
        # Validate the exact bytes before they replace the current allowlist.
        load_manifest(temporary)
        os.replace(temporary, path)
        os.chmod(path, 0o600)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        if temporary.exists():
            temporary.unlink()


class LarkReadClient:
    """Narrow wrapper around the official CLI's documented read shortcuts."""

    def __init__(self, cli_path: Optional[Path] = None, *, timeout_seconds: int = 30):
        configured = cli_path or Path(
            os.environ.get("COMPLIANCE_WATCH_LARK_CLI", str(DEFAULT_LARK_CLI))
        )
        self.cli_path = _regular_executable(configured)
        self.timeout_seconds = max(5, min(int(timeout_seconds), 60))
        self.version = self._read_version()

    def _process(self, arguments: list[str], *, json_output: bool = True) -> Any:
        command = [str(self.cli_path), *arguments]
        if json_output:
            command.extend(("--as", "user", "--format", "json"))
        environment = dict(os.environ)
        environment["NO_COLOR"] = "1"
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                stdin=subprocess.DEVNULL,
                timeout=self.timeout_seconds,
                check=False,
                env=environment,
            )
        except subprocess.TimeoutExpired as error:
            raise LarkReadError("lark_cli_timeout") from error
        if not json_output:
            if completed.returncode != 0:
                raise LarkReadError("lark_cli_version_failed")
            return completed.stdout.strip()
        if completed.returncode != 0:
            code = "lark_cli_read_failed"
            try:
                error_payload = _extract_json(completed.stderr)
                error = error_payload.get("error", {})
                kind = str(error.get("type") or "api")
                if re.fullmatch(r"[a-z0-9_-]{1,40}", kind):
                    code = f"lark_cli_{kind}_failed"
            except LarkReadError:
                pass
            raise LarkReadError(code)
        payload = _extract_json(completed.stdout)
        if payload.get("ok") is not True or not isinstance(payload.get("data"), dict):
            raise LarkReadError("lark_cli_read_contract_invalid")
        return payload["data"]

    def _read_version(self) -> str:
        raw = str(self._process(["--version"], json_output=False))
        match = VERSION.search(raw)
        if not match:
            raise LarkReadError("lark_cli_version_invalid")
        return match.group(1)

    def _resolve(self, source: dict[str, Any]) -> tuple[str, str]:
        parsed = urlsplit(source["source_url"])
        if source["source_kind"] == "wiki":
            data = self._process(
                ["wiki", "+node-get", "--node-token", source["source_url"]]
            )
            object_type = str(data.get("obj_type") or "")
            if object_type not in {"sheet", "bitable", "docx"}:
                raise LarkReadError("structured_source_object_type_unsupported")
            return object_type, _token(
                data.get("obj_token"), "structured_source_object_token_invalid"
            )

        segments = [segment for segment in parsed.path.split("/") if segment]
        expected = "sheets" if source["source_kind"] == "sheet" else "base"
        if len(segments) < 2 or segments[0] != expected:
            raise LarkReadError("structured_source_direct_locator_invalid")
        return source["source_kind"], _token(
            segments[1], "structured_source_object_token_invalid"
        )

    @staticmethod
    def _sheet_fields(data: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        ranges = data.get("ranges")
        if not isinstance(ranges, list) or len(ranges) != 1:
            raise LarkReadError("structured_source_sheet_range_invalid")
        cells = ranges[0].get("cells") if isinstance(ranges[0], dict) else None
        if not isinstance(cells, list) or not cells:
            raise LarkReadError("structured_source_sheet_cells_missing")

        selected_index = -1
        selected_names: list[tuple[int, str]] = []
        for row_index, row in enumerate(cells[:10]):
            if not isinstance(row, list):
                continue
            names: list[tuple[int, str]] = []
            for position, cell in enumerate(row[:MAX_FIELDS]):
                value = cell.get("value") if isinstance(cell, dict) else None
                name = _safe_field_name(value)
                if name:
                    names.append((position, name))
            values = [name for _, name in names]
            if len(names) < 2 or len(values) != len(set(values)):
                continue
            if any(len(name) > 40 for name in values):
                continue
            next_row = cells[row_index + 1] if row_index + 1 < len(cells) else []
            next_non_empty = sum(
                1
                for cell in next_row[:MAX_FIELDS]
                if isinstance(cell, dict) and str(cell.get("value") or "").strip()
            ) if isinstance(next_row, list) else 0
            if next_non_empty < 1:
                continue
            selected_index = row_index
            selected_names = names
            break
        if selected_index < 0:
            raise LarkReadError("structured_source_sheet_header_unresolved")

        fields = [
            {"name": name, "position": position, "field_type": "cell", "multiple": False}
            for position, name in selected_names
        ]
        sample_rows = cells[selected_index + 1 : selected_index + 2]
        non_empty = 0
        if sample_rows and isinstance(sample_rows[0], list):
            non_empty = sum(
                1
                for cell in sample_rows[0][:MAX_FIELDS]
                if isinstance(cell, dict) and str(cell.get("value") or "").strip()
            )
        sample_shape = {
            "sampled": bool(sample_rows),
            "sample_rows": 1 if sample_rows else 0,
            "non_empty_field_count": non_empty,
            "truncated": bool(ranges[0].get("truncated")),
            "header_row": selected_index + 1,
        }
        return fields, sample_shape

    def _bitable_fields(self, object_token: str, target: str) -> list[dict[str, Any]]:
        fields_payload = self._process(
            [
                "base",
                "+field-list",
                "--base-token",
                object_token,
                "--table-id",
                target,
                "--limit",
                str(MAX_FIELDS),
            ]
        )
        field_items = fields_payload.get("fields")
        if (
            fields_payload.get("has_more") is True
            or not isinstance(field_items, list)
            or not 1 <= len(field_items) <= MAX_FIELDS
        ):
            raise LarkReadError("structured_source_bitable_fields_invalid")
        fields: list[dict[str, Any]] = []
        names: set[str] = set()
        for position, item in enumerate(field_items):
            if not isinstance(item, dict):
                raise LarkReadError("structured_source_bitable_field_invalid")
            name = _safe_field_name(item.get("name"))
            if not name or name in names:
                raise LarkReadError("structured_source_bitable_field_name_invalid")
            names.add(name)
            fields.append(
                {
                    "name": name,
                    "position": position,
                    "field_type": str(item.get("type") or "unknown")[:80],
                    "multiple": bool(item.get("multiple")),
                }
            )
        return fields

    def sheet_locator_candidates(
        self,
        source: dict[str, Any],
        *,
        source_id: str,
    ) -> dict[str, Any]:
        """List bounded workbook metadata without reading or returning cell values.

        Raw sheet IDs are retained only inside the server-side result so a later
        selection can be revalidated.  The loopback API exposes opaque candidate
        references and sanitized labels instead.
        """

        object_type, object_token = self._resolve(source)
        if object_type != "sheet":
            raise LarkReadError("structured_source_sheet_locator_not_applicable")
        workbook = self._process(
            ["sheets", "+workbook-info", "--spreadsheet-token", object_token]
        )
        sheets = workbook.get("sheets")
        if not isinstance(sheets, list) or not 2 <= len(sheets) <= MAX_SHEETS:
            raise LarkReadError("structured_source_sheet_locator_not_ambiguous")

        metadata: list[dict[str, Any]] = []
        sheet_ids: set[str] = set()
        for position, item in enumerate(sheets):
            if not isinstance(item, dict):
                raise LarkReadError("structured_source_sheet_metadata_invalid")
            sheet_id = _token(
                item.get("sheet_id"), "structured_source_sheet_id_invalid"
            )
            if sheet_id in sheet_ids:
                raise LarkReadError("structured_source_sheet_metadata_invalid")
            sheet_ids.add(sheet_id)
            title = _safe_field_name(item.get("title"))
            metadata.append(
                {
                    "sheet_id": sheet_id,
                    "position": position + 1,
                    "label": safe_excerpt(title, 160) if title else f"子表 {position + 1}",
                }
            )

        revision = safe_excerpt(workbook.get("revision"), 160) or "unavailable"
        context_hash = hashlib.sha256(
            json_dump(
                {
                    "source_id": source_id,
                    "revision": revision,
                    "sheets": [
                        {
                            "sheet_id": item["sheet_id"],
                            "label": item["label"],
                            "position": item["position"],
                        }
                        for item in metadata
                    ],
                }
            ).encode("utf-8")
        ).hexdigest()
        for item in metadata:
            item["candidate_ref"] = stable_id(
                "cwsheetloc",
                source_id,
                item["sheet_id"],
                context_hash,
            )
        return {
            "selection_context_hash": context_hash,
            "items": metadata,
        }

    def observe(self, source: dict[str, Any]) -> Optional[dict[str, Any]]:
        object_type, object_token = self._resolve(source)
        query = parse_qs(urlsplit(source["source_url"]).query, keep_blank_values=False)

        if object_type == "docx":
            return None
        if object_type == "sheet":
            query_target = _single_query_value(query, "sheet")
            locator = source.get("locator", {})
            locator_target = ""
            if isinstance(locator, dict) and locator.get("sheet"):
                locator_target = _token(
                    locator["sheet"], "structured_source_sheet_locator_invalid"
                )
            if query_target and locator_target and query_target != locator_target:
                raise LarkReadError("structured_source_sheet_locator_conflict")
            workbook = self._process(
                ["sheets", "+workbook-info", "--spreadsheet-token", object_token]
            )
            sheets = workbook.get("sheets")
            if not isinstance(sheets, list) or not 1 <= len(sheets) <= MAX_SHEETS:
                raise LarkReadError("structured_source_sheet_metadata_invalid")
            sheet_ids: list[str] = []
            for item in sheets:
                if not isinstance(item, dict):
                    raise LarkReadError("structured_source_sheet_metadata_invalid")
                sheet_id = _token(
                    item.get("sheet_id"), "structured_source_sheet_id_invalid"
                )
                if sheet_id in sheet_ids:
                    raise LarkReadError("structured_source_sheet_metadata_invalid")
                sheet_ids.append(sheet_id)
            target = query_target or locator_target
            discovered_locator: dict[str, str] = {}
            if not target:
                if len(sheet_ids) != 1:
                    return None
                target = sheet_ids[0]
                discovered_locator = {"sheet": target}
            if target not in sheet_ids:
                raise LarkReadError("structured_source_sheet_not_found")
            cells = self._process(
                [
                    "sheets",
                    "+cells-get",
                    "--spreadsheet-token",
                    object_token,
                    "--sheet-id",
                    target,
                    "--range",
                    SHEET_READ_RANGE,
                    "--include",
                    "value",
                ]
            )
            fields, sample_shape = self._sheet_fields(cells)
            revision = cells.get("revision", workbook.get("revision", "unavailable"))
            return {
                "resolved_object_type": "sheet",
                "upstream_revision": str(revision),
                "field_schema": fields,
                "sample_shape": sample_shape,
                "discovered_locator": discovered_locator,
            }

        target = _single_query_value(query, "table")
        if not target:
            return None
        fields = self._bitable_fields(object_token, target)
        fields.sort(key=lambda field: field["name"].casefold())
        for position, field in enumerate(fields):
            field["position"] = position
        record_arguments = [
            "base",
            "+record-list",
            "--base-token",
            object_token,
            "--table-id",
            target,
            "--limit",
            "1",
        ]
        view = _single_query_value(query, "view")
        if view:
            record_arguments.extend(("--view-id", view))
        records = self._process(record_arguments)
        rows = records.get("data")
        first_row = rows[0] if isinstance(rows, list) and rows else []
        non_empty = sum(
            1 for value in first_row[:MAX_FIELDS] if value not in (None, "", [], {})
        ) if isinstance(first_row, list) else 0
        sample_shape = {
            "sampled": bool(isinstance(rows, list) and rows),
            "sample_rows": 1 if isinstance(rows, list) and rows else 0,
            "non_empty_field_count": non_empty,
            "truncated": bool(records.get("has_more")),
            "header_row": 0,
        }
        return {
            "resolved_object_type": "bitable",
            "upstream_revision": f"schema:{_schema_fingerprint(fields)}",
            "field_schema": fields,
            "sample_shape": sample_shape,
        }

    def preview_records(
        self,
        source: dict[str, Any],
        *,
        field_names: list[str],
        limit: int,
        expected_schema_fingerprint: str,
    ) -> dict[str, Any]:
        """Read a bounded Bitable projection without returning source record IDs."""

        if not 1 <= len(field_names) <= MAX_PREVIEW_FIELDS:
            raise LarkReadError("structured_source_preview_fields_invalid")
        if len(set(field_names)) != len(field_names) or any(
            _safe_field_name(name) != name for name in field_names
        ):
            raise LarkReadError("structured_source_preview_fields_invalid")
        if not 1 <= int(limit) <= MAX_PREVIEW_RECORDS:
            raise LarkReadError("structured_source_preview_limit_invalid")
        if not re.fullmatch(r"[0-9a-f]{64}", expected_schema_fingerprint):
            raise LarkReadError("structured_source_preview_schema_invalid")

        object_type, object_token = self._resolve(source)
        if object_type != "bitable":
            raise LarkReadError("structured_source_preview_object_type_unsupported")
        query = parse_qs(urlsplit(source["source_url"]).query, keep_blank_values=False)
        target = _single_query_value(query, "table")
        if not target:
            raise LarkReadError("structured_source_table_missing")

        live_fields = _canonical_field_schema(
            self._bitable_fields(object_token, target), "bitable"
        )
        if _schema_fingerprint(live_fields) != expected_schema_fingerprint:
            raise LarkReadError("structured_source_preview_schema_changed")
        available = {field["name"] for field in live_fields}
        if not set(field_names).issubset(available):
            raise LarkReadError("structured_source_preview_field_missing")

        arguments = [
            "base",
            "+record-list",
            "--base-token",
            object_token,
            "--table-id",
            target,
        ]
        view = _single_query_value(query, "view")
        if view:
            arguments.extend(("--view-id", view))
        for field_name in field_names:
            arguments.extend(("--field-id", field_name))
        arguments.extend(("--limit", str(limit)))
        payload = self._process(arguments)

        response_fields = payload.get("fields")
        record_ids = payload.get("record_id_list")
        rows = payload.get("data")
        if (
            not isinstance(response_fields, list)
            or not isinstance(record_ids, list)
            or not isinstance(rows, list)
            or response_fields != field_names
            or len(record_ids) != len(rows)
            or len(rows) > limit
        ):
            raise LarkReadError("structured_source_preview_contract_invalid")
        records: list[dict[str, Any]] = []
        for record_id, row in zip(record_ids, rows):
            if not isinstance(row, list) or len(row) != len(field_names):
                raise LarkReadError("structured_source_preview_row_invalid")
            records.append(
                {
                    "record_id": _token(
                        record_id, "structured_source_preview_record_id_invalid"
                    ),
                    "values": row,
                }
            )
        return {
            "fields": list(field_names),
            "records": records,
            "has_more": bool(payload.get("has_more")),
        }

    def read_checklist_rows(
        self,
        source: dict[str, Any],
        *,
        expected_fields: list[str],
    ) -> dict[str, Any]:
        """Read one allowlisted Checklist Sheet through a fixed, bounded range.

        This path is intentionally separate from generic record preview.  It
        accepts no caller-controlled source, locator, range, or field names and
        returns only scalar, credential-redacted display text.  Raw cells,
        formulas, source tokens, and complex objects never leave this adapter.
        """

        if len(expected_fields) != 7 or any(
            _safe_field_name(field) != field for field in expected_fields
        ):
            raise LarkReadError("checklist_expected_fields_invalid")

        object_type, object_token = self._resolve(source)
        if object_type != "sheet":
            raise LarkReadError("checklist_source_not_sheet")
        query = parse_qs(urlsplit(source["source_url"]).query, keep_blank_values=False)
        query_target = _single_query_value(query, "sheet")
        locator = source.get("locator", {})
        locator_target = ""
        if isinstance(locator, dict) and locator.get("sheet"):
            locator_target = _token(
                locator["sheet"], "checklist_sheet_locator_invalid"
            )
        if query_target and locator_target and query_target != locator_target:
            raise LarkReadError("checklist_sheet_locator_conflict")
        target = query_target or locator_target
        if not target:
            raise LarkReadError("checklist_sheet_locator_missing")

        # The caller has already matched the owner-only manifest locator to the
        # current registered source version.  Let the bounded cells read itself
        # prove that the fixed sheet exists instead of spawning a redundant
        # workbook metadata process before every browse or save-time recheck.
        payload = self._process(
            [
                "sheets",
                "+cells-get",
                "--spreadsheet-token",
                object_token,
                "--sheet-id",
                target,
                "--range",
                CHECKLIST_READ_RANGE,
                "--include",
                "value",
            ]
        )
        ranges = payload.get("ranges")
        if not isinstance(ranges, list) or len(ranges) != 1:
            raise LarkReadError("checklist_sheet_range_invalid")
        selected_range = ranges[0]
        cells = selected_range.get("cells") if isinstance(selected_range, dict) else None
        if not isinstance(cells, list) or not cells:
            raise LarkReadError("checklist_sheet_cells_missing")
        if bool(selected_range.get("truncated")) or len(cells) > MAX_CHECKLIST_ROWS + 2:
            raise LarkReadError("checklist_sheet_rows_truncated")

        header = cells[0]
        if not isinstance(header, list):
            raise LarkReadError("checklist_sheet_header_invalid")
        observed_fields = [
            _safe_field_name(cell.get("value") if isinstance(cell, dict) else None)
            for cell in header[:7]
        ]
        if observed_fields != expected_fields or any(
            isinstance(cell, dict) and cell.get("value") not in (None, "")
            for cell in header[7:]
        ):
            raise LarkReadError("checklist_sheet_schema_changed")

        rows: list[dict[str, Any]] = []
        hidden_value_count = 0
        truncated_value_count = 0
        for row_number, row in enumerate(cells[1:], start=2):
            if not isinstance(row, list):
                raise LarkReadError("checklist_sheet_row_invalid")
            if any(
                isinstance(cell, dict) and cell.get("value") not in (None, "")
                for cell in row[7:]
            ):
                raise LarkReadError("checklist_sheet_schema_changed")
            values: list[str] = []
            for column_index, cell in enumerate(row[:7]):
                raw_value = cell.get("value") if isinstance(cell, dict) else None
                if raw_value in (None, ""):
                    values.append("")
                elif column_index == 6:
                    # Attachment cells frequently contain private URLs or rich
                    # objects.  The browser only needs to know that supporting
                    # material exists; the actual value stays in the source.
                    hidden_value_count += 1
                    values.append("请回原始资料查看")
                elif isinstance(raw_value, (str, int, float, bool)):
                    cleaned = safe_excerpt(raw_value, 500)
                    if len(str(raw_value)) > len(cleaned):
                        truncated_value_count += 1
                    values.append(cleaned)
                else:
                    hidden_value_count += 1
                    values.append("复杂内容，请打开原始资料")
            values.extend([""] * (7 - len(values)))
            if any(values):
                rows.append({"row_number": row_number, "values": values})

        if len(rows) > MAX_CHECKLIST_ROWS:
            raise LarkReadError("checklist_sheet_rows_truncated")

        return {
            "fields": list(expected_fields),
            "rows": rows,
            "observed_at": now_iso(),
            "hidden_value_count": hidden_value_count,
            "truncated_value_count": truncated_value_count,
            "has_more": False,
        }


def verify_manifest(
    database: Database,
    path: Path,
    *,
    client: Optional[LarkReadClient] = None,
) -> dict[str, Any]:
    """Verify only manifest-selected sources and persist no business values."""

    sources = load_manifest(path)
    reader = client or LarkReadClient()
    observed_at = now_iso()
    counts = {
        "seen": len(sources),
        "resolved_only": 0,
        "api_verified": 0,
        "records_sampled": 0,
        "failed": 0,
    }
    errors: list[dict[str, str]] = []
    updated: list[dict[str, Any]] = []
    for source in sources:
        next_source = dict(source)
        try:
            observation = reader.observe(source)
            next_source["observed_at"] = observed_at
            if observation is None:
                counts["resolved_only"] += 1
                updated.append(
                    _without_current_field_contract(
                        source,
                        observed_at=observed_at,
                        health_status="partial",
                        field_snapshot_status="screen_observed",
                        coverage_summary=(
                            source["coverage_summary"]
                            if source.get("health_status") == "partial"
                            and source.get("field_snapshot_status") == "screen_observed"
                            else (
                                "已只读解析到对象，但当前缺少明确表/视图定位或对象不是字段表；"
                                "只保留元数据入口，不沿用历史字段合同。"
                            )
                        ),
                    )
                )
                continue
            fields = _canonical_field_schema(
                observation["field_schema"], observation["resolved_object_type"]
            )
            fingerprint = _schema_fingerprint(fields)
            schema_revision = f"schema-sha256:{fingerprint}"
            schema_changed = _schema_semantically_changed(
                source.get("observed_field_schema", []),
                fields,
                observation["resolved_object_type"],
            )
            current_map = source.get("original_field_map", {})
            next_source.update(
                {
                    "locator": {
                        **source.get("locator", {}),
                        **observation.get("discovered_locator", {}),
                    },
                    "source_revision": schema_revision,
                    "schema_version": "feishu-api-schema-v1",
                    "mapping_version": _next_mapping_version(
                        source.get("mapping_version", "v1"), schema_changed=schema_changed
                    ),
                    "coverage_summary": (
                        "已通过登录用户只读 API 核验字段形状与有限样本形状；未保存业务单元格或记录值，"
                        "责任、期限、完成状态和技术结论仍禁止自动确认。"
                    ),
                    "original_field_map": {
                        field["name"]: list(current_map.get(field["name"], []))
                        for field in fields
                    },
                    "observed_field_schema": fields,
                    "health_status": "healthy",
                    "coverage_status": (
                        "records_sampled"
                        if observation["sample_shape"].get("sampled")
                        else "schema_verified"
                    ),
                    "field_snapshot_status": "api_verified",
                    "verification": {
                        "resolved_object_type": observation["resolved_object_type"],
                        "upstream_revision": observation["upstream_revision"],
                        "schema_fingerprint": fingerprint,
                        "sample_shape": observation["sample_shape"],
                        "cli_version": reader.version,
                        "verified_at": observed_at,
                    },
                }
            )
            counts["api_verified"] += 1
            if next_source["coverage_status"] == "records_sampled":
                counts["records_sampled"] += 1
        except LarkReadError as error:
            counts["failed"] += 1
            next_source = _without_current_field_contract(
                source,
                observed_at=observed_at,
                health_status="degraded",
                field_snapshot_status="unavailable",
                coverage_summary=(
                    "本次只读核验失败；历史快照仅供回放，当前字段合同不可用。"
                ),
            )
            errors.append(
                {
                    "source_ref": stable_id("cwsource", source["source_key"]),
                    "error_code": error.code,
                }
            )
        updated.append(next_source)

    write_manifest_atomic(path, updated)
    imported = import_manifest(database, path)
    return {
        **counts,
        "structured_sources_created": imported["created"],
        "structured_sources_versioned": imported["versioned"],
        "structured_sources_unchanged": imported["unchanged"],
        "field_snapshots_created": imported["field_snapshots_created"],
        "field_snapshots_unchanged": imported["field_snapshots_unchanged"],
        "manifest_schema": MANIFEST_SCHEMA,
        "cli_version": reader.version,
        "errors": errors,
        "external_write": False,
        "upstream_write": False,
        "business_values_persisted": False,
    }
