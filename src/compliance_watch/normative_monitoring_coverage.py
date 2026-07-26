"""Verified company regulation paths and conservative monitoring strategies.

The maintained Markdown table is the human-auditable source.  This adapter
turns its verified paths and official links into a bounded operational view
without promoting any path into a product-applicability conclusion.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from .official_acquisition import official_acquisition
from .security import canonical_https_url, stable_id, validate_https_shape


REFERENCE_RELATIVE_PATH = Path(
    "docs/reference/2026-07-19-公司涉及认证法规官方来源链接表.md"
)
REFERENCE_SCHEMA = "compliance-watch-normative-monitoring-coverage/v1"
EXPECTED_PATH_COUNT = 51
EXPECTED_SOURCE_COUNT = 82

_ROW = re.compile(r"^\|\s*(\d+)\s*\|")
_LINK = re.compile(r"\[([^\]]+)\]\((https://[^)]+)\)")
_METADATA_HOSTS = {
    "std.samr.gov.cn",
    "webstore.ansi.org",
    "webstore.iec.ch",
    "www.shopulstandards.com",
    "www.din.de",
    "www.dinmedia.de",
    "www.nsf.org",
}
_MANUAL_QUERY_HOSTS = {
    "certificates.iecee.org",
    "shinsei.e-gov.go.jp",
}
_EUR_LEX_LANGUAGE_SEGMENTS = {
    "bg", "bul", "cs", "ces", "da", "dan", "de", "deu", "el", "ell",
    "en", "eng", "es", "spa", "et", "est", "fi", "fin", "fr", "fra",
    "ga", "gle", "hr", "hrv", "hu", "hun", "it", "ita", "lt", "lit",
    "lv", "lav", "mt", "mlt", "nl", "nld", "pl", "pol", "pt", "por",
    "ro", "ron", "sk", "slk", "sl", "slv", "sv", "swe",
}


def normative_source_identity_url(url: str) -> str:
    """Return a reviewed official-resource identity used by the crosswalk.

    EUR-Lex ELI Official Journal links may add an EU language segment without
    changing the legal act identity. Version-dated consolidated texts remain
    distinct so an older company link cannot be mistaken for the current text.
    """

    canonical = canonical_https_url(url)
    parsed = urlsplit(canonical)
    path_segments = parsed.path.rstrip("/").split("/")
    if (
        (parsed.hostname or "").lower() == "eur-lex.europa.eu"
        and len(path_segments) >= 3
        and path_segments[-2] == "oj"
        and path_segments[-1].lower() in _EUR_LEX_LANGUAGE_SEGMENTS
    ):
        canonical = urlunsplit(
            (
                parsed.scheme,
                parsed.netloc,
                "/".join(path_segments[:-1]),
                parsed.query,
                "",
            )
        )
    return canonical


def _capture_strategy(url: str) -> dict[str, str]:
    parsed = validate_https_shape(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path.lower()
    acquisition = official_acquisition(url)
    public_acquisition = {
        "acquisition_mode": acquisition["acquisition_mode"],
        "acquisition_url": acquisition["acquisition_url"],
    }
    if host in _MANUAL_QUERY_HOSTS:
        return {
            "capture_mode": "manual_query",
            "frequency": "manual",
            "storage_policy": "review_receipt_only",
            "rights_boundary": "查询结果依赖人工条件，不自动批量抓取或保存结果集",
            **public_acquisition,
        }
    if acquisition["acquisition_mode"] == "official_document":
        return {
            "capture_mode": "public_document",
            "frequency": "monthly",
            "storage_policy": "owner_only_snapshot_and_diff",
            "rights_boundary": (
                "只缓存经审核的主管机构或正式法规登记处公开文件，保留原证据回链，"
                "不绕过登录、付费墙或访问限制"
            ),
            **public_acquisition,
        }
    if host in _METADATA_HOSTS:
        return {
            "capture_mode": "official_metadata",
            "frequency": "monthly",
            "storage_policy": "owner_only_metadata_and_diff",
            "rights_boundary": "只保存官方公开元数据、版本信息和哈希，不抓取受版权保护正文",
            **public_acquisition,
        }
    if path.endswith((".pdf", "show_file.aspx")):
        return {
            "capture_mode": "public_document",
            "frequency": "monthly",
            "storage_policy": "owner_only_snapshot_and_diff",
            "rights_boundary": "仅缓存公开官方文件，遵守站点规则且不绕过访问限制",
            **public_acquisition,
        }
    strategy = {
        "capture_mode": "public_page",
        "frequency": "weekly",
        "storage_policy": "owner_only_snapshot_and_diff",
        "rights_boundary": "仅抓取公开官方页面，遵守站点规则且不绕过登录或反自动化限制",
        **public_acquisition,
    }
    if strategy["acquisition_mode"] in {
        "official_xml_api",
        "official_dynamic_xml_api",
    }:
        strategy["capture_mode"] = "official_api"
        strategy["rights_boundary"] = (
            "只调用主管机关公开法令 API 并保存返回正文、哈希和差异；不批量查询个人或证书数据"
        )
    elif strategy["acquisition_mode"] == "official_page":
        strategy["rights_boundary"] = (
            "只抓取经审核的主管机构或正式法规登记处公开页面，保留原证据回链，"
            "不绕过登录或反自动化限制"
        )
    return strategy


def monitoring_strategy(url: str) -> dict[str, str]:
    """Return the bounded strategy used by both maintained and reused sources."""

    return _capture_strategy(url)


def load_normative_monitoring_coverage(root: Path) -> dict[str, Any]:
    """Parse the maintained verified-link table and assign bounded strategies."""

    path = root / REFERENCE_RELATIVE_PATH
    if path.is_symlink() or not path.is_file():
        raise ValueError("normative_monitoring_reference_missing")
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as error:
        raise ValueError("normative_monitoring_reference_unreadable") from error

    items: list[dict[str, Any]] = []
    source_urls: set[str] = set()
    for line in lines:
        match = _ROW.match(line)
        if not match:
            continue
        columns = [column.strip() for column in line.split("|")[1:-1]]
        if len(columns) != 8:
            raise ValueError("normative_monitoring_reference_columns_invalid")
        sequence = int(match.group(1))
        links = _LINK.findall(columns[6])
        if not links:
            raise ValueError("normative_monitoring_reference_links_missing")
        sources: list[dict[str, Any]] = []
        for label, url in links:
            if url in source_urls:
                raise ValueError("normative_monitoring_reference_url_duplicate")
            source_urls.add(url)
            sources.append(
                {
                    "source_id": stable_id("cwnormsource", url),
                    "label": label.strip(),
                    "url": url,
                    **_capture_strategy(url),
                }
            )
        items.append(
            {
                "coverage_id": f"cwnormcoverage_{sequence:02d}",
                "sequence": sequence,
                "jurisdiction": columns[1],
                "name": columns[2],
                "nature": columns[3],
                "company_evidence_status": columns[4],
                "official_body": columns[5],
                "next_step": columns[7],
                "applicability_status": "unassessed",
                "sources": sources,
            }
        )

    if [item["sequence"] for item in items] != list(
        range(1, EXPECTED_PATH_COUNT + 1)
    ):
        raise ValueError("normative_monitoring_reference_sequence_invalid")
    if len(items) != EXPECTED_PATH_COUNT or len(source_urls) != EXPECTED_SOURCE_COUNT:
        raise ValueError("normative_monitoring_reference_count_invalid")
    return {
        "schema": REFERENCE_SCHEMA,
        "verified_at": "2026-07-26",
        "reference_path": REFERENCE_RELATIVE_PATH.as_posix(),
        "items": items,
    }
