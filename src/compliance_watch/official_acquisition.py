"""Reviewed acquisition endpoints for official sources.

The human-facing source URL remains the stable evidence link.  A profile may
select a separate endpoint only when the same official authority, or the
authority's official legislation register, exposes a stable public API, page,
or document for the same governed subject.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

from .security import canonical_https_url


def _ecfr_part_profile(title: str, part: str) -> dict[str, Any]:
    """Return the reviewed two-step eCFR API profile for one CFR part.

    eCFR's full-content endpoint requires an edition date.  The part-filtered
    versions endpoint supplies the latest issue date, which the monitor then
    resolves to the complete XML for that exact part.

    Official API documentation:
    https://www.ecfr.gov/developers/documentation/api/v1
    """

    resolver_url = (
        f"https://www.ecfr.gov/api/versioner/v1/versions/title-{title}.json?"
        f"part={part}"
    )
    return {
        "acquisition_mode": "official_dynamic_xml_api",
        "acquisition_url": resolver_url,
        "resolver_kind": "ecfr_latest_part_xml",
        "resolver_url": resolver_url,
        "ecfr_title": title,
        "ecfr_part": part,
        "acquisition_domain": "www.ecfr.gov",
        "profile_id": f"ecfr_title_{title}_part_{part}_latest_xml_v1",
        "resolver_max_response_bytes": 2 * 1024 * 1024,
        "max_response_bytes": 2 * 1024 * 1024,
        "sanitize_embedded_images": False,
    }


_NHC_CURRENT_FOOD_SAFETY_CATALOG = (
    "https://www.nhc.gov.cn/sps/spaqmu/202601/"
    "b8bc7bf0fd6243c1914d8c0708d9929a/files/"
    "%E9%A3%9F%E5%93%81%E5%AE%89%E5%85%A8%E5%9B%BD%E5%AE%B6%E6%A0%87%E5%87%86"
    "%E7%9B%AE%E5%BD%95%EF%BC%88%E6%88%AA%E8%87%B32025%E5%B9%B49%E6%9C%88"
    "%E5%85%B11725%E9%A1%B9%EF%BC%89.pdf"
)


_OFFICIAL_ACQUISITION_PROFILES: dict[str, dict[str, Any]] = {
    canonical_https_url(
        "https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-2"
    ): _ecfr_part_profile("47", "2"),
    canonical_https_url(
        "https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-15"
    ): _ecfr_part_profile("47", "15"),
    canonical_https_url(
        "https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-18"
    ): _ecfr_part_profile("47", "18"),
    canonical_https_url(
        "https://www.fda.gov/food/packaging-food-contact-substances-fcs/"
        "determining-regulatory-status-components-food-contact-material"
    ): _ecfr_part_profile("21", "174"),
    canonical_https_url(
        "https://www.fda.gov/food/packaging-food-contact-substances-fcs/"
        "inventory-food-contact-substances-listed-21-cfr"
    ): _ecfr_part_profile("21", "186"),
    canonical_https_url(
        "https://www.iecee.org/certification/iecee-cb-scheme"
    ): {
        "acquisition_mode": "official_document",
        "acquisition_url": "https://assets.iec.ch/public/cab/iecee01-s_ed5.1.pdf",
        "acquisition_domain": "assets.iec.ch",
        "profile_id": "iecee_basic_rules_public_pdf_v1",
        "max_response_bytes": 8 * 1024 * 1024,
        "sanitize_embedded_images": False,
    },
    canonical_https_url("https://laws.e-gov.go.jp/law/325M50080000014"): {
        "acquisition_mode": "official_xml_api",
        "acquisition_url": (
            "https://laws.e-gov.go.jp/api/1/lawdata/325M50080000014"
        ),
        "acquisition_domain": "laws.e-gov.go.jp",
        "profile_id": "egov_law_api_v1",
        "max_response_bytes": 32 * 1024 * 1024,
        "sanitize_embedded_images": True,
    },
    canonical_https_url(
        "https://www.meti.go.jp/english/policy/economy/consumer/pse/index.html"
    ): {
        "acquisition_mode": "official_xml_api",
        "acquisition_url": (
            "https://laws.e-gov.go.jp/api/1/lawdata/336AC0000000234"
        ),
        "acquisition_domain": "laws.e-gov.go.jp",
        "profile_id": "egov_pse_law_api_v1",
        "max_response_bytes": 32 * 1024 * 1024,
        "sanitize_embedded_images": True,
    },
    canonical_https_url(
        "https://www.acma.gov.au/step-5-label-your-product"
    ): {
        "acquisition_mode": "official_page",
        "acquisition_url": "https://www.legislation.gov.au/F2018L00028/latest",
        "acquisition_domain": "www.legislation.gov.au",
        "profile_id": "australia_rcm_emc_notice_latest_v1",
        "max_response_bytes": 8 * 1024 * 1024,
        "sanitize_embedded_images": False,
    },
    canonical_https_url(
        "https://ncclaw.ncc.gov.tw/FLAW/FLAWDAT0201.aspx?beginpos=4&id=FL094200"
    ): {
        "acquisition_mode": "official_document",
        "acquisition_url": (
            "https://api.ncc.gov.tw/chncc/app/data/doc?"
            "aplistdn=undefined&detailNo=4&id=59&module=commonMessage11&"
            "preview=undefined&serno=43378_538_news&type=s"
        ),
        "acquisition_domain": "api.ncc.gov.tw",
        "profile_id": "ncc_radio_equipment_rules_public_pdf_v1",
        "max_response_bytes": 8 * 1024 * 1024,
        "sanitize_embedded_images": False,
    },
    canonical_https_url(
        "https://www.ncc.gov.tw/chinese/show_file.aspx?"
        "file_sn=64839&ft=P&table_name=news"
    ): {
        "acquisition_mode": "official_document",
        "acquisition_url": (
            "https://api.ncc.gov.tw/chncc/app/data/doc?"
            "aplistdn=undefined&detailNo=3&id=60&module=commonMessage12&"
            "preview=undefined&serno=50390_563_news&type=s"
        ),
        "acquisition_domain": "api.ncc.gov.tw",
        "profile_id": "ncc_type_approval_process_public_pdf_v1",
        "max_response_bytes": 8 * 1024 * 1024,
        "sanitize_embedded_images": False,
    },
    canonical_https_url(
        "https://www.ncc.gov.tw/english/files/12013/102_968_170120_1.pdf"
    ): {
        "acquisition_mode": "official_document",
        "acquisition_url": (
            "https://api.ncc.gov.tw/chncc/app/data/doc?"
            "aplistdn=undefined&detailNo=1465258040927195136&id=1179&"
            "module=commonMessage1179&preview=undefined&"
            "serno=47143_2000406_news&type=s"
        ),
        "acquisition_domain": "api.ncc.gov.tw",
        "profile_id": "ncc_lp0002_version_register_public_pdf_v1",
        "max_response_bytes": 8 * 1024 * 1024,
        "sanitize_embedded_images": False,
    },
    canonical_https_url(
        "https://istkdb.ncc.gov.tw/kdb/News_Detail/News/A04M4J0T/"
    ): {
        "acquisition_mode": "official_document",
        "acquisition_url": (
            "https://api.ncc.gov.tw/chncc/app/data/doc?"
            "aplistdn=undefined&detailNo=1465258040927195136&id=1179&"
            "module=commonMessage1179&preview=undefined&"
            "serno=47143_2000406_news&type=s"
        ),
        "acquisition_domain": "api.ncc.gov.tw",
        "profile_id": "ncc_lp0002_version_register_public_pdf_v1",
        "max_response_bytes": 8 * 1024 * 1024,
        "sanitize_embedded_images": False,
    },
    canonical_https_url(
        "https://jdih.pom.go.id/download/rule/842/20/2019/Kemasan%20Pangan"
    ): {
        "acquisition_mode": "official_page",
        "acquisition_url": (
            "https://jdih.pom.go.id/view/slide/842/20/2019/"
            "5e494fe05b1254c3816a5925a5e1faa7"
        ),
        "acquisition_domain": "jdih.pom.go.id",
        "profile_id": "bpom_food_packaging_20_2019_status_page_v1",
        "max_response_bytes": 8 * 1024 * 1024,
        "sanitize_embedded_images": False,
    },
    canonical_https_url(
        "https://www.nsf.org/nsf-standards/standards-portfolio/"
        "food-equipment-standards"
    ): {
        "acquisition_mode": "official_page",
        "acquisition_url": (
            "https://standards.nsf.org/communities/community-home?"
            "CommunityKey=6b8a9ee1-1bb0-4af7-9a40-018976f8abc7"
        ),
        "acquisition_domain": "standards.nsf.org",
        "profile_id": "nsf_food_equipment_joint_committee_v1",
        "max_response_bytes": 8 * 1024 * 1024,
        "sanitize_embedded_images": False,
    },
    canonical_https_url(
        "https://webstore.ansi.org/standards/nsf/nsfansi2024"
    ): {
        "acquisition_mode": "official_page",
        "acquisition_url": (
            "https://standards.nsf.org/discussion/"
            "nsfansi-4-2025-commercial-cooking-rethermalization-and-"
            "powered-hot-food-holding-and-transportation-equipment-uploaded"
        ),
        "acquisition_domain": "standards.nsf.org",
        "profile_id": "nsf_ansi_4_successor_publication_v1",
        "max_response_bytes": 8 * 1024 * 1024,
        "sanitize_embedded_images": False,
    },
    canonical_https_url(
        "https://www.nhc.gov.cn/sps/c100088/201611/"
        "6f792a23fc294c1a90bebbbac1edf288.shtml"
    ): {
        "acquisition_mode": "official_document",
        "acquisition_url": _NHC_CURRENT_FOOD_SAFETY_CATALOG,
        "acquisition_domain": "www.nhc.gov.cn",
        "profile_id": "nhc_food_safety_catalog_for_2016_fcm_release_v1",
        "max_response_bytes": 8 * 1024 * 1024,
        "sanitize_embedded_images": False,
    },
    canonical_https_url(
        "https://www.nhc.gov.cn/sps/c100088/202309/"
        "4ad44d9d1b0647f8b46ea443ce935309.shtml"
    ): {
        "acquisition_mode": "official_document",
        "acquisition_url": (
            "https://www.nhc.gov.cn/cms-search/downFiles/"
            "64fdce7455e9454d9aea63579b78cb38.pdf"
        ),
        "acquisition_domain": "www.nhc.gov.cn",
        "profile_id": "nhc_2023_issue_9_food_standard_bulletin_pdf_v1",
        "max_response_bytes": 8 * 1024 * 1024,
        "sanitize_embedded_images": False,
    },
    canonical_https_url(
        "https://www.nhc.gov.cn/sps/c100088/202509/"
        "5dc5e1e2b26d4d27a7913b9e71bbe931.shtml"
    ): {
        "acquisition_mode": "official_document",
        "acquisition_url": _NHC_CURRENT_FOOD_SAFETY_CATALOG,
        "acquisition_domain": "www.nhc.gov.cn",
        "profile_id": "nhc_food_safety_catalog_for_2025_fcm_release_v1",
        "max_response_bytes": 8 * 1024 * 1024,
        "sanitize_embedded_images": False,
    },
}


def official_acquisition(source_url: str) -> dict[str, Any]:
    """Resolve the reviewed fetch endpoint without changing the evidence URL."""

    canonical_source = canonical_https_url(source_url)
    profile = _OFFICIAL_ACQUISITION_PROFILES.get(canonical_source)
    if not profile:
        acquisition_domain = urlsplit(canonical_source).hostname or ""
        return {
            "acquisition_mode": "direct",
            "acquisition_url": canonical_source,
            "acquisition_domain": acquisition_domain,
            "profile_id": "direct",
            "max_response_bytes": 8 * 1024 * 1024,
            "sanitize_embedded_images": False,
        }
    return {
        **profile,
        "acquisition_url": canonical_https_url(profile["acquisition_url"]),
    }
