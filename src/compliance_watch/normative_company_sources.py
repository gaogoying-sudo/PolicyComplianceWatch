"""Owner-only company normative index and licensed original manifest.

The source file lives below ``data/private``. It may contain internal Feishu
locators, so callers must never copy the raw manifest into public reports,
logs, API errors, or version-controlled fixtures.
"""

from __future__ import annotations

import json
import re
import stat
from pathlib import Path
from typing import Any


MANIFEST_SCHEMA = "compliance-watch-normative-company-sources/v1"
SOURCE_KINDS = {
    "official",
    "company_folder",
    "third_party",
    "filename_only",
    "missing_or_purchase",
}
ITEM_ID = re.compile(r"^cwcompany_normative_[0-9]{4}$")
ASSET_ID = re.compile(r"^cworig_[A-Za-z0-9_]{4,112}$")
FILE_TOKEN = re.compile(r"^[A-Za-z0-9_-]{8,128}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
MAX_ITEMS = 500
MAX_ORIGINALS = 100


def _text(
    value: Any,
    field: str,
    *,
    max_length: int,
    allow_empty: bool = False,
) -> str:
    if not isinstance(value, str):
        raise ValueError(f"normative_company_{field}_invalid")
    text = value.strip()
    if (not text and not allow_empty) or len(text) > max_length:
        raise ValueError(f"normative_company_{field}_invalid")
    return text


def _private_regular_file(path: Path) -> Path:
    if path.is_symlink() or not path.is_file():
        raise ValueError("normative_company_manifest_missing")
    mode = path.stat().st_mode
    if not stat.S_ISREG(mode) or mode & 0o077:
        raise ValueError("normative_company_manifest_not_owner_only")
    return path


def _item(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("normative_company_item_invalid")
    item_id = _text(raw.get("item_id"), "item_id", max_length=64)
    if not ITEM_ID.fullmatch(item_id):
        raise ValueError("normative_company_item_id_invalid")
    row_number = raw.get("row_number")
    if not isinstance(row_number, int) or not 2 <= row_number <= 100000:
        raise ValueError("normative_company_row_number_invalid")
    source_kind = _text(raw.get("source_kind"), "source_kind", max_length=40)
    if source_kind not in SOURCE_KINDS:
        raise ValueError("normative_company_source_kind_invalid")
    evidence_status = _text(
        raw.get("evidence_status"), "evidence_status", max_length=20
    )
    if evidence_status != "candidate":
        raise ValueError("normative_company_evidence_status_invalid")
    result = {
        "item_id": item_id,
        "row_number": row_number,
        "jurisdiction": _text(
            raw.get("jurisdiction", ""),
            "jurisdiction",
            max_length=160,
            allow_empty=True,
        ),
        "category": _text(
            raw.get("category", ""), "category", max_length=80, allow_empty=True
        ),
        "domain": _text(
            raw.get("domain", ""), "domain", max_length=80, allow_empty=True
        ),
        "identifier": _text(
            raw.get("identifier", ""),
            "identifier",
            max_length=300,
            allow_empty=True,
        ),
        "title": _text(
            raw.get("title", ""), "title", max_length=800, allow_empty=True
        ),
        "source_ref": _text(
            raw.get("source_ref", ""),
            "source_ref",
            max_length=1600,
            allow_empty=True,
        ),
        "source_kind": source_kind,
        "evidence_status": evidence_status,
    }
    for field in ("formal_document_id", "original_asset_id"):
        if field in raw:
            result[field] = _text(raw.get(field), field, max_length=160)
    if result.get("original_asset_id") and not ASSET_ID.fullmatch(
        result["original_asset_id"]
    ):
        raise ValueError("normative_company_original_asset_id_invalid")
    return result


def _original(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        raise ValueError("normative_company_original_invalid")
    asset_id = _text(raw.get("asset_id"), "asset_id", max_length=120)
    if not ASSET_ID.fullmatch(asset_id):
        raise ValueError("normative_company_asset_id_invalid")
    file_token = _text(raw.get("file_token"), "file_token", max_length=128)
    if not FILE_TOKEN.fullmatch(file_token):
        raise ValueError("normative_company_file_token_invalid")
    expected_sha256 = _text(
        raw.get("expected_sha256"), "expected_sha256", max_length=64
    )
    if not SHA256.fullmatch(expected_sha256):
        raise ValueError("normative_company_expected_sha256_invalid")
    local_relative_path = _text(
        raw.get("local_relative_path"), "local_relative_path", max_length=220
    )
    expected_path = f"normative-originals/{asset_id}.pdf"
    if local_relative_path != expected_path:
        raise ValueError("normative_company_local_path_invalid")
    return {
        "asset_id": asset_id,
        "file_token": file_token,
        "source_file_url": _text(
            raw.get("source_file_url"), "source_file_url", max_length=1000
        ),
        "expected_name": _text(
            raw.get("expected_name"), "expected_name", max_length=400
        ),
        "local_relative_path": local_relative_path,
        "expected_sha256": expected_sha256,
    }


def load_company_normative_manifest(path: Path) -> dict[str, Any]:
    """Validate and return one owner-only company source snapshot."""

    _private_regular_file(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError("normative_company_manifest_invalid") from error
    if not isinstance(raw, dict) or raw.get("schema") != MANIFEST_SCHEMA:
        raise ValueError("normative_company_manifest_schema_invalid")
    source = raw.get("source")
    if not isinstance(source, dict):
        raise ValueError("normative_company_source_invalid")
    items_raw = raw.get("items")
    originals_raw = raw.get("original_assets")
    if (
        not isinstance(items_raw, list)
        or len(items_raw) > MAX_ITEMS
        or not isinstance(originals_raw, list)
        or len(originals_raw) > MAX_ORIGINALS
    ):
        raise ValueError("normative_company_manifest_size_invalid")
    items = [_item(item) for item in items_raw]
    originals = [_original(item) for item in originals_raw]
    if len({item["item_id"] for item in items}) != len(items):
        raise ValueError("normative_company_item_id_duplicate")
    if len({item["asset_id"] for item in originals}) != len(originals):
        raise ValueError("normative_company_asset_id_duplicate")
    source_row_count = source.get("source_row_count")
    if source_row_count != len(items):
        raise ValueError("normative_company_source_row_count_mismatch")
    return {
        "schema": MANIFEST_SCHEMA,
        "observed_at": _text(
            raw.get("observed_at"), "observed_at", max_length=80
        ),
        "source": {
            "display_name": _text(
                source.get("display_name"), "display_name", max_length=160
            ),
            "source_revision": _text(
                source.get("source_revision"), "source_revision", max_length=80
            ),
            "source_row_count": source_row_count,
            "source_url": _text(
                source.get("source_url"), "source_url", max_length=1000
            ),
        },
        "items": items,
        "original_assets": originals,
    }
