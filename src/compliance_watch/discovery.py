"""Candidate-source discovery with evidence lineage and deterministic de-duplication."""

from __future__ import annotations

import hashlib
import html
import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Iterable
from urllib.parse import urlsplit

from .connectors import SourceRecord
from .security import canonical_https_url, safe_excerpt, stable_id
from .storage import Database, json_dump


URL_PATTERN = re.compile(r"https?://[^\s<>\]\)\}\"']+", re.IGNORECASE)
STANDARD_PATTERN = re.compile(
    r"\b(?:IEC|EN|CISPR|ISO|UL|CSA|GB|GB/T|JIS|J|KN|KS)\s*[-:]?\s*\d{3,6}(?:[-:]\d+)*(?::\d{4})?\b",
    re.IGNORECASE,
)
BLOCKED_DOMAIN_PARTS = (
    "feishu.",
    "larkoffice.",
    "chatgpt.",
    "openai.",
    "github.",
    "taobao.",
    "tmall.",
    "jd.com",
    "weixin.",
    "bilibili.",
)
OFFICIAL_ORGS = {
    "iec.ch": ("IEC 国际电工委员会", "global"),
    "iso.org": ("ISO 国际标准化组织", "global"),
    "fcc.gov": ("美国联邦通信委员会", "US"),
    "gov.uk": ("英国政府", "UK"),
    "europa.eu": ("欧盟官方机构", "EU"),
    "canada.ca": ("加拿大政府", "CA"),
    "meti.go.jp": ("日本经济产业省", "JP"),
    "rra.go.kr": ("韩国国立电波研究院", "KR"),
    "bsmi.gov.tw": ("台湾标准检验机构", "TW"),
    "samr.gov.cn": ("中国市场监管部门", "CN"),
    "cnca.gov.cn": ("中国认证认可主管部门", "CN"),
}
INSTITUTIONAL_ORGS = {
    "ul.com": "UL Solutions",
    "tuv.com": "TUV Rheinland",
    "tuvsud.com": "TUV SUD",
    "sgs.com": "SGS",
    "intertek.com": "Intertek",
    "jqa.jp": "JQA",
}


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def domain_suffix_match(domain: str, suffix: str) -> bool:
    return domain == suffix or domain.endswith("." + suffix)


def classify_domain(domain: str) -> tuple[str, str, str]:
    domain = domain.lower().rstrip(".")
    for suffix, (name, region) in OFFICIAL_ORGS.items():
        if domain_suffix_match(domain, suffix):
            return "official", name, region
    if domain.endswith((".gov", ".gov.cn", ".go.jp", ".go.kr", ".gov.tw")):
        return "official", domain, "unknown"
    for suffix, name in INSTITUTIONAL_ORGS.items():
        if domain_suffix_match(domain, suffix):
            return "institutional", name, "unknown"
    return "secondary", domain, "unknown"


def extract_urls(text: str) -> list[tuple[str, str]]:
    results: list[tuple[str, str]] = []
    for match in URL_PATTERN.finditer(text):
        raw = html.unescape(match.group(0)).rstrip(".,;:!?，。；：！？")
        try:
            canonical = canonical_https_url(raw)
        except ValueError:
            continue
        domain = urlsplit(canonical).hostname or ""
        if any(part in domain for part in BLOCKED_DOMAIN_PARTS):
            continue
        start = max(0, match.start() - 180)
        end = min(len(text), match.end() + 180)
        results.append((canonical, safe_excerpt(text[start:end], 360)))
    return results


def extract_standards(text: str) -> list[str]:
    return list(dict.fromkeys(re.sub(r"\s+", " ", item.upper()) for item in STANDARD_PATTERN.findall(text)))


def related_markets(text: str) -> list[str]:
    mapping = {
        "日本": "JP",
        "PSE": "JP",
        "METI": "JP",
        "美国": "US",
        "FCC": "US",
        "欧盟": "EU",
        "CE": "EU",
        "韩国": "KR",
        "KC": "KR",
        "台湾": "TW",
        "BSMI": "TW",
        "中国": "CN",
        "CCC": "CN",
    }
    folded = text.casefold()
    return sorted({code for token, code in mapping.items() if token.casefold() in folded})


def related_products(text: str) -> list[str]:
    folded = text.casefold()
    products = []
    for token, label in (
        ("炒菜机器人", "炒菜机器人"),
        ("商用烹饪", "商用烹饪设备"),
        ("商用厨房", "商用厨房设备"),
        ("电磁加热", "电磁加热设备"),
        ("induction", "电磁加热设备"),
    ):
        if token.casefold() in folded:
            products.append(label)
    return list(dict.fromkeys(products))


def _upsert_source_ref(connection: Any, record: SourceRecord, timestamp: str) -> None:
    connection.execute(
        """
        INSERT INTO source_refs(
            source_ref_id,source_system,source_id,source_type,title,path_or_url,
            modified_at,content_hash,access_scope,metadata_json,evidence_locator_json,
            first_seen_at,last_seen_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
        ON CONFLICT(source_system,source_id) DO UPDATE SET
            source_type=excluded.source_type,title=excluded.title,path_or_url=excluded.path_or_url,
            modified_at=excluded.modified_at,content_hash=excluded.content_hash,
            access_scope=excluded.access_scope,metadata_json=excluded.metadata_json,
            evidence_locator_json=excluded.evidence_locator_json,last_seen_at=excluded.last_seen_at
        """,
        (
            record.source_ref_id,
            record.source_system,
            record.source_id,
            record.source_type,
            record.title,
            record.path_or_url,
            record.modified_at,
            record.content_hash,
            record.access_scope,
            json_dump(record.metadata),
            json_dump(record.evidence_locator),
            timestamp,
            timestamp,
        ),
    )


@dataclass
class DiscoveryStats:
    records_scanned: int = 0
    urls_seen: int = 0
    evidence_created: int = 0
    candidates_created: int = 0
    candidates_updated: int = 0
    official_candidates: int = 0
    institutional_candidates: int = 0
    secondary_candidates: int = 0

    def as_dict(self) -> dict[str, int]:
        return dict(self.__dict__)


def discover_candidates(
    database: Database,
    records: Iterable[SourceRecord],
) -> DiscoveryStats:
    timestamp = now_iso()
    stats = DiscoveryStats()
    with database.transaction() as connection:
        for record in records:
            stats.records_scanned += 1
            _upsert_source_ref(connection, record, timestamp)
            for canonical, context in extract_urls(record.text):
                stats.urls_seen += 1
                domain = (urlsplit(canonical).hostname or "").lower()
                official_status, source_name, region = classify_domain(domain)
                standards = extract_standards(context)
                markets = related_markets(context)
                products = related_products(context)
                evidence_id = stable_id(
                    "cwev",
                    record.source_ref_id,
                    canonical,
                    hashlib.sha256(context.encode("utf-8")).hexdigest(),
                )
                connection.execute(
                    """
                    INSERT OR IGNORE INTO evidence_refs(
                        evidence_id,source_ref_id,locator_json,excerpt,content_hash,created_at
                    ) VALUES(?,?,?,?,?,?)
                    """,
                    (
                        evidence_id,
                        record.source_ref_id,
                        json_dump(record.evidence_locator),
                        context,
                        hashlib.sha256(context.encode("utf-8")).hexdigest(),
                        timestamp,
                    ),
                )
                if connection.execute("SELECT changes() ").fetchone()[0]:
                    stats.evidence_created += 1
                existing = connection.execute(
                    "SELECT * FROM source_candidates WHERE canonical_url=?", (canonical,)
                ).fetchone()
                base_confidence = {"official": 0.88, "institutional": 0.74, "secondary": 0.42}[official_status]
                candidate_id = stable_id("cwcand", canonical)
                if existing:
                    combined_standards = sorted(set(json.loads(existing["related_standards_json"])) | set(standards))
                    combined_markets = sorted(set(json.loads(existing["related_markets_json"])) | set(markets))
                    combined_products = sorted(set(json.loads(existing["related_products_json"])) | set(products))
                    connection.execute(
                        """
                        UPDATE source_candidates SET source_name=?,domain=?,country_or_region=?,
                            official_status=?,related_products_json=?,related_markets_json=?,
                            related_standards_json=?,historical_reference_count=?,confidence=?,last_seen_at=?
                        WHERE candidate_id=?
                        """,
                        (
                            source_name,
                            domain,
                            region,
                            official_status,
                            json_dump(combined_products),
                            json_dump(combined_markets),
                            json_dump(combined_standards),
                            int(existing["historical_reference_count"]),
                            max(float(existing["confidence"]), base_confidence),
                            timestamp,
                            existing["candidate_id"],
                        ),
                    )
                    candidate_id = existing["candidate_id"]
                    stats.candidates_updated += 1
                else:
                    connection.execute(
                        """
                        INSERT INTO source_candidates(
                            candidate_id,source_name,url,canonical_url,domain,country_or_region,
                            official_status,related_products_json,related_markets_json,
                            related_standards_json,historical_reference_count,confidence,
                            first_seen_at,last_seen_at
                        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                        """,
                        (
                            candidate_id,
                            source_name,
                            canonical,
                            canonical,
                            domain,
                            region,
                            official_status,
                            json_dump(products),
                            json_dump(markets),
                            json_dump(standards),
                            1,
                            base_confidence,
                            timestamp,
                            timestamp,
                        ),
                    )
                    stats.candidates_created += 1
                connection.execute(
                    "INSERT OR IGNORE INTO candidate_evidence(candidate_id,evidence_id) VALUES(?,?)",
                    (candidate_id, evidence_id),
                )
                reference_count = connection.execute(
                    "SELECT COUNT(*) FROM candidate_evidence WHERE candidate_id=?",
                    (candidate_id,),
                ).fetchone()[0]
                confidence = min(0.98, base_confidence + max(0, reference_count - 1) * 0.01)
                connection.execute(
                    """
                    UPDATE source_candidates
                    SET historical_reference_count=?,confidence=?,last_seen_at=?
                    WHERE candidate_id=?
                    """,
                    (reference_count, confidence, timestamp, candidate_id),
                )
                setattr(
                    stats,
                    f"{official_status}_candidates",
                    getattr(stats, f"{official_status}_candidates") + 1,
                )
    return stats


def recommended_candidates(database: Database, limit: int = 30) -> list[dict[str, Any]]:
    return database.query(
        """
        SELECT candidate_id,source_name,canonical_url,domain,country_or_region,
               official_status,historical_reference_count,confidence,approval_state,
               related_standards_json,related_markets_json,related_products_json
        FROM source_candidates
        WHERE approval_state='candidate' AND official_status IN ('official','institutional')
        ORDER BY confidence DESC,historical_reference_count DESC,last_seen_at DESC
        LIMIT ?
        """,
        (limit,),
    )
