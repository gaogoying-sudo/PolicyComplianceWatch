"""Reviewed links from company candidates to verified official sources.

The company source manifest preserves the original internal locator and source
kind.  This checked-in overlay records only an opaque candidate id, a
content-bound fingerprint, and public official URLs.  A stale fingerprint or a
URL that is absent from the verified monitoring catalog is ignored by the
service, so this review layer cannot silently rewrite the source snapshot or
promote product applicability.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from .security import canonical_https_url
from .storage import json_dump


REVIEWED_LINKS_RELATIVE_PATH = Path(
    "configs/compliance-watch/normative-company-reviewed-links.v1.json"
)
REVIEWED_LINKS_SCHEMA = "compliance-watch-normative-company-reviewed-links/v1"
ITEM_ID = re.compile(r"^cwcompany_normative_[0-9]{4}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")
MAX_ITEMS = 500
MAX_URLS_PER_ITEM = 8


def company_normative_item_fingerprint(item: dict[str, Any]) -> str:
    """Bind a review to the exact normalized company candidate identity."""

    identity = {
        field: str(item.get(field) or "").strip()
        for field in (
            "item_id",
            "jurisdiction",
            "category",
            "domain",
            "identifier",
            "title",
        )
    }
    return hashlib.sha256(json_dump(identity).encode("utf-8")).hexdigest()


def load_company_normative_reviewed_links(root: Path) -> dict[str, Any]:
    """Load the bounded public-source review overlay.

    The overlay never contains internal locators or document bodies.  Invalid
    structure fails closed; item-level fingerprint drift is handled by the
    caller so unaffected candidates can remain available.
    """

    path = root / REVIEWED_LINKS_RELATIVE_PATH
    if path.is_symlink() or not path.is_file():
        raise ValueError("normative_company_reviewed_links_missing")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError("normative_company_reviewed_links_invalid") from error
    if not isinstance(raw, dict) or raw.get("schema") != REVIEWED_LINKS_SCHEMA:
        raise ValueError("normative_company_reviewed_links_schema_invalid")
    reviewed_at = raw.get("reviewed_at")
    if not isinstance(reviewed_at, str) or not reviewed_at.strip():
        raise ValueError("normative_company_reviewed_at_invalid")
    items = raw.get("items")
    if not isinstance(items, list) or len(items) > MAX_ITEMS:
        raise ValueError("normative_company_reviewed_items_invalid")

    normalized: list[dict[str, Any]] = []
    seen_item_ids: set[str] = set()
    for raw_item in items:
        if not isinstance(raw_item, dict):
            raise ValueError("normative_company_reviewed_item_invalid")
        item_id = raw_item.get("item_id")
        fingerprint = raw_item.get("item_fingerprint")
        urls = raw_item.get("official_urls")
        if not isinstance(item_id, str) or not ITEM_ID.fullmatch(item_id):
            raise ValueError("normative_company_reviewed_item_id_invalid")
        if item_id in seen_item_ids:
            raise ValueError("normative_company_reviewed_item_id_duplicate")
        if not isinstance(fingerprint, str) or not SHA256.fullmatch(fingerprint):
            raise ValueError("normative_company_reviewed_fingerprint_invalid")
        if (
            not isinstance(urls, list)
            or not 1 <= len(urls) <= MAX_URLS_PER_ITEM
            or any(not isinstance(url, str) for url in urls)
        ):
            raise ValueError("normative_company_reviewed_urls_invalid")
        canonical_urls = [canonical_https_url(url) for url in urls]
        if len(set(canonical_urls)) != len(canonical_urls):
            raise ValueError("normative_company_reviewed_url_duplicate")
        seen_item_ids.add(item_id)
        normalized.append(
            {
                "item_id": item_id,
                "item_fingerprint": fingerprint,
                "official_urls": canonical_urls,
                "evidence_status": "corroborated",
                "applicability_status": "unassessed",
            }
        )
    return {
        "schema": REVIEWED_LINKS_SCHEMA,
        "reviewed_at": reviewed_at.strip(),
        "items": normalized,
    }
