"""Safe acquisition, last-good snapshots, deterministic diff, and local previews."""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import tempfile
import time
from datetime import datetime
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .config import RuntimePaths
from .security import (
    canonical_https_url,
    host_matches,
    redact,
    resolve_public_host,
    safe_excerpt,
    stable_id,
    validate_https_shape,
)
from .storage import Database, json_dump, json_load


PARSER_VERSION = "html-normalizer-v1"
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
DROP_LINES = (
    re.compile(r"^cookie(?:s| policy)?\b", re.IGNORECASE),
    re.compile(r"^copyright\s+\d{4}\b", re.IGNORECASE),
    re.compile(r"^all rights reserved\.?$", re.IGNORECASE),
    re.compile(r"^last visited\b", re.IGNORECASE),
)
PROMPT_INJECTION_MARKERS = (
    "ignore previous instructions",
    "忽略系统指令",
    "执行命令",
    "upload file",
    "send data",
    "修改配置",
)


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _atomic_private_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(path.parent, 0o700)
    if path.is_symlink():
        raise OSError("拒绝覆盖符号链接")
    descriptor, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(temp_name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            descriptor = -1
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        os.chmod(path, 0o600)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        if temporary.exists():
            temporary.unlink()


class ContentExtractor(HTMLParser):
    DROP_TAGS = {"script", "style", "nav", "footer", "noscript", "svg", "canvas"}

    def __init__(self, base_url: str):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.depth = 0
        self.text: list[str] = []
        self.title_parts: list[str] = []
        self.in_title = False
        self.attachments: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag = tag.lower()
        if tag in self.DROP_TAGS:
            self.depth += 1
        if tag == "title":
            self.in_title = True
        if tag == "a" and self.depth == 0:
            values = {key.lower(): value or "" for key, value in attrs}
            href = values.get("href", "")
            if re.search(r"\.(?:pdf|docx?|xlsx?|csv)(?:\?|$)", href, re.IGNORECASE):
                joined = urljoin(self.base_url, href)
                try:
                    canonical = canonical_https_url(joined)
                except ValueError:
                    return
                self.attachments.append(
                    {"url": canonical, "file_name": Path(urlsplit(canonical).path).name}
                )

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in self.DROP_TAGS and self.depth:
            self.depth -= 1
        if tag == "title":
            self.in_title = False

    def handle_data(self, data: str) -> None:
        if self.depth:
            return
        value = re.sub(r"\s+", " ", unescape(data)).strip()
        if not value:
            return
        if self.in_title:
            self.title_parts.append(value)
        self.text.append(value)


def normalize_html(payload: bytes, base_url: str, encoding: str = "utf-8") -> dict[str, Any]:
    text = payload.decode(encoding or "utf-8", errors="replace")
    parser = ContentExtractor(base_url)
    parser.feed(text)
    normalized: list[str] = []
    seen: set[str] = set()
    for raw_line in parser.text:
        line = re.sub(r"\s+", " ", redact(raw_line)).strip()
        if not line or any(pattern.search(line) for pattern in DROP_LINES):
            continue
        key = line.casefold()
        if key in seen:
            continue
        seen.add(key)
        normalized.append(line)
    attachment_map = {item["url"]: item for item in parser.attachments}
    return {
        "title": safe_excerpt(" ".join(parser.title_parts), 300),
        "text": "\n".join(normalized),
        "attachments": list(attachment_map.values()),
        "untrusted_instruction_markers": sorted(
            marker for marker in PROMPT_INJECTION_MARKERS if marker in text.casefold()
        ),
    }


class SafeRedirectHandler(HTTPRedirectHandler):
    def __init__(self, official_domain: str):
        super().__init__()
        self.official_domain = official_domain

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str):
        parsed = validate_https_shape(newurl)
        if not host_matches(parsed.hostname or "", self.official_domain):
            raise HTTPError(newurl, code, "redirect left approved domain", headers, fp)
        resolve_public_host(parsed.hostname or "")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _target(database: Database, target_id: str) -> dict[str, Any]:
    row = database.one(
        """
        SELECT t.*,s.official_domain,s.name AS source_name,s.official_status,
               s.status AS source_status
        FROM monitor_targets t JOIN source_entities s ON s.source_id=t.source_id
        WHERE t.target_id=?
        """,
        (target_id,),
    )
    if not row:
        raise KeyError("monitor_target_not_found")
    return row


def _validate_target_for_fetch(target: dict[str, Any]) -> None:
    if target["source_status"] not in {"active_test", "active"}:
        raise ValueError("来源实体未激活")
    if target["status"] not in {"active_test", "active"}:
        raise ValueError("监控目标未激活")
    parsed = validate_https_shape(target["canonical_url"])
    if not host_matches(parsed.hostname or "", target["official_domain"]):
        raise ValueError("监控目标主机不属于已审核来源域名")
    resolve_public_host(parsed.hostname or "")


def _insert_snapshot(
    database: Database,
    paths: RuntimePaths,
    target_id: str,
    raw_payload: bytes,
    normalized: dict[str, Any],
    *,
    source_kind: str,
    http_status: Optional[int],
    etag: str = "",
    last_modified: str = "",
    simulation: bool = False,
    make_last_good: bool = True,
) -> tuple[dict[str, Any], bool]:
    normalized_text = normalized["text"]
    content_hash = hashlib.sha256(normalized_text.encode("utf-8")).hexdigest()
    snapshot_id = stable_id("cwsnap", target_id, content_hash, int(simulation))
    raw_path = paths.snapshots_root / target_id / f"{snapshot_id}.bin"
    normalized_path = paths.cache_root / f"{content_hash}.txt"
    existing_snapshot = database.one(
        "SELECT snapshot_id FROM snapshots WHERE snapshot_id=?", (snapshot_id,)
    )
    if not existing_snapshot or not raw_path.is_file():
        _atomic_private_bytes(raw_path, raw_payload)
    if not existing_snapshot or not normalized_path.is_file():
        _atomic_private_bytes(normalized_path, normalized_text.encode("utf-8"))
    timestamp = now_iso()
    created = False
    with database.transaction() as connection:
        existing = connection.execute(
            "SELECT snapshot_id FROM snapshots WHERE snapshot_id=?", (snapshot_id,)
        ).fetchone()
        if not existing:
            connection.execute(
                """
                INSERT INTO snapshots(
                    snapshot_id,target_id,content_hash,raw_path,normalized_path,title,
                    fetched_at,parser_version,is_last_good,source_kind,http_status,etag,
                    last_modified,attachments_json,simulation
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    snapshot_id,
                    target_id,
                    content_hash,
                    str(raw_path),
                    str(normalized_path),
                    normalized.get("title", ""),
                    timestamp,
                    PARSER_VERSION,
                    1 if make_last_good and not simulation else 0,
                    source_kind,
                    http_status,
                    etag,
                    last_modified,
                    json_dump(normalized.get("attachments", [])),
                    1 if simulation else 0,
                ),
            )
            created = True
        if make_last_good and not simulation:
            connection.execute(
                "UPDATE snapshots SET is_last_good=0 WHERE target_id=? AND snapshot_id<>?",
                (target_id, snapshot_id),
            )
            connection.execute(
                "UPDATE snapshots SET is_last_good=1,fetched_at=? WHERE snapshot_id=?",
                (timestamp, snapshot_id),
            )
    snapshot = database.one("SELECT * FROM snapshots WHERE snapshot_id=?", (snapshot_id,))
    assert snapshot is not None
    return snapshot, created


def _read_snapshot_text(snapshot: dict[str, Any]) -> str:
    path = Path(snapshot["normalized_path"])
    if not path.is_file():
        raise FileNotFoundError("normalized_snapshot_missing")
    return path.read_text(encoding="utf-8", errors="replace")


def _diff_fragments(before: str, after: str) -> list[dict[str, Any]]:
    old_lines = before.splitlines()
    new_lines = after.splitlines()
    matcher = difflib.SequenceMatcher(a=old_lines, b=new_lines, autojunk=False)
    fragments: list[dict[str, Any]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        before_text = "\n".join(old_lines[i1:i2])
        after_text = "\n".join(new_lines[j1:j2])
        combined = f"{before_text}\n{after_text}".strip()
        noise = bool(combined) and all(
            any(pattern.search(line) for pattern in DROP_LINES)
            for line in combined.splitlines()
            if line.strip()
        )
        fragments.append(
            {
                "operation": {"replace": "modified", "delete": "removed", "insert": "added"}[tag],
                "before_text": safe_excerpt(before_text, 4000),
                "after_text": safe_excerpt(after_text, 4000),
                "noise_filtered": noise,
                "reason": "global_noise_rule" if noise else "",
            }
        )
    return fragments


def _classify_change(fragments: list[dict[str, Any]], simulation: bool) -> tuple[str, str]:
    text = " ".join(
        fragment["before_text"] + " " + fragment["after_text"]
        for fragment in fragments
        if not fragment["noise_filtered"]
    ).casefold()
    if simulation:
        return "effective_date_change", "P2"
    if any(token in text for token in ("withdrawn", "superseded", "废止", "替代")):
        return "replacement_or_withdrawal", "P1"
    if any(token in text for token in ("effective date", "生效日期", "实施日期")):
        return "effective_date_change", "P1"
    if any(token in text for token in ("limit", "限值", "test requirement", "测试项目")):
        return "test_requirement_change", "P1"
    if any(token in text for token in ("application form", "申请表", "guidance", "指南", "faq")):
        return "form_or_guidance_update", "P2"
    return "informational_update", "P3"


def create_change_event(
    database: Database,
    target: dict[str, Any],
    old_snapshot: dict[str, Any],
    new_snapshot: dict[str, Any],
    *,
    simulation: bool,
) -> tuple[Optional[dict[str, Any]], bool]:
    if old_snapshot["content_hash"] == new_snapshot["content_hash"]:
        return None, False
    fragments = _diff_fragments(
        _read_snapshot_text(old_snapshot), _read_snapshot_text(new_snapshot)
    )
    meaningful = [fragment for fragment in fragments if not fragment["noise_filtered"]]
    if not meaningful:
        return None, False
    change_type, severity = _classify_change(fragments, simulation)
    event_key = hashlib.sha256(
        "\x1f".join(
            (
                target["target_id"],
                old_snapshot["content_hash"],
                new_snapshot["content_hash"],
                change_type,
            )
        ).encode("utf-8")
    ).hexdigest()
    event_id = stable_id("cwevent", event_key)
    timestamp = now_iso()
    summary = (
        "受控演练：用于验证日期变化检测、证据链和通知幂等；不代表官方页面发生变化。"
        if simulation
        else f"监控目标检测到 {len(meaningful)} 处有效差异，等待人工研判。"
    )
    created = False
    with database.transaction() as connection:
        existing = connection.execute(
            "SELECT event_id FROM change_events WHERE event_key=?", (event_key,)
        ).fetchone()
        if existing:
            event_id = existing["event_id"]
        else:
            connection.execute(
                """
                INSERT INTO change_events(
                    event_id,event_key,target_id,old_snapshot_id,new_snapshot_id,
                    change_type,severity,summary,status,simulation,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    event_id,
                    event_key,
                    target["target_id"],
                    old_snapshot["snapshot_id"],
                    new_snapshot["snapshot_id"],
                    change_type,
                    severity,
                    summary,
                    "pending_review",
                    1 if simulation else 0,
                    timestamp,
                ),
            )
            for index, fragment in enumerate(fragments):
                connection.execute(
                    """
                    INSERT INTO change_fragments(
                        fragment_id,event_id,fragment_order,operation,before_text,
                        after_text,noise_filtered,reason
                    ) VALUES(?,?,?,?,?,?,?,?)
                    """,
                    (
                        stable_id("cwfrag", event_id, index),
                        event_id,
                        index,
                        fragment["operation"],
                        fragment["before_text"],
                        fragment["after_text"],
                        1 if fragment["noise_filtered"] else 0,
                        fragment["reason"],
                    ),
                )
            created = True
    event = database.one("SELECT * FROM change_events WHERE event_id=?", (event_id,))
    assert event is not None
    ensure_four_layer_interpretation(database, event, target)
    return event, created


def ensure_four_layer_interpretation(
    database: Database, event: dict[str, Any], target: dict[str, Any]
) -> dict[str, Any]:
    existing = database.one(
        "SELECT * FROM ai_interpretation_versions WHERE event_id=? ORDER BY version_no DESC LIMIT 1",
        (event["event_id"],),
    )
    if existing:
        return existing
    simulation = bool(event["simulation"])
    facts = [
        event["summary"],
        f"差异类型候选：{event['change_type']}；事件等级候选：{event['severity']}。",
    ]
    potential = [
        "该变化可能涉及此监控目标配置中关联的产品、市场或标准；当前仅为影响初判。"
    ]
    uncertainties = [
        "尚不能确认是否适用于公司的具体产品或现有证书。",
        "尚不能确认是否需要补测、整改、换证或重新认证。",
    ]
    human_review = [
        "认证负责人核对官方原文、适用范围和实施日期。",
        "涉及设计或测试结论时，由安规、EMC或研发技术责任人签字。",
    ]
    if simulation:
        uncertainties.insert(0, "这是受控模拟差异，不能作为任何法规事实或业务决定。")
    payload = {
        "facts": facts,
        "potential_impact": potential,
        "uncertainties": uncertainties,
        "human_review": human_review,
    }
    output_hash = hashlib.sha256(json_dump(payload).encode("utf-8")).hexdigest()
    interpretation_id = stable_id("cwinterp", event["event_id"], output_hash)
    with database.transaction() as connection:
        connection.execute(
            """
            INSERT INTO ai_interpretation_versions(
                interpretation_id,event_id,version_no,analysis_kind,model_name,
                prompt_version,facts_json,potential_impact_json,uncertainties_json,
                human_review_json,confidence,output_hash,created_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                interpretation_id,
                event["event_id"],
                1,
                "rules_only_fallback",
                "none",
                "four-layer-v1",
                json_dump(facts),
                json_dump(potential),
                json_dump(uncertainties),
                json_dump(human_review),
                0.55 if not simulation else 1.0,
                output_hash,
                now_iso(),
            ),
        )
    result = database.one(
        "SELECT * FROM ai_interpretation_versions WHERE interpretation_id=?",
        (interpretation_id,),
    )
    assert result is not None
    return result


def fetch_target(
    database: Database,
    paths: RuntimePaths,
    target_id: str,
    run_id: str,
) -> dict[str, Any]:
    target = _target(database, target_id)
    _validate_target_for_fetch(target)
    previous = database.one(
        "SELECT * FROM snapshots WHERE target_id=? AND is_last_good=1 ORDER BY fetched_at DESC LIMIT 1",
        (target_id,),
    )
    fetch_run_id = stable_id("cwfetch", run_id, target_id)
    started = now_iso()
    started_monotonic = time.monotonic()
    with database.transaction() as connection:
        connection.execute(
            """
            INSERT OR REPLACE INTO fetch_runs(
                fetch_run_id,run_id,target_id,started_at,status
            ) VALUES(?,?,?,?,?)
            """,
            (fetch_run_id, run_id, target_id, started, "running"),
        )
    try:
        request = Request(
            target["canonical_url"],
            headers={
                "User-Agent": "ComplianceWatch/0.1 (local read-only monitor)",
                "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.8",
            },
            method="GET",
        )
        opener = build_opener(SafeRedirectHandler(target["official_domain"]))
        with opener.open(request, timeout=int(target["timeout_seconds"])) as response:
            http_status = int(response.status)
            payload = response.read(MAX_RESPONSE_BYTES + 1)
            if len(payload) > MAX_RESPONSE_BYTES:
                raise ValueError("response_too_large")
            content_type = response.headers.get_content_type()
            if content_type not in {"text/html", "application/xhtml+xml"}:
                raise ValueError(f"unsupported_content_type:{content_type}")
            normalized = normalize_html(
                payload,
                response.geturl(),
                response.headers.get_content_charset() or "utf-8",
            )
            if len(normalized["text"].strip()) < 80:
                raise ValueError("normalized_content_too_short")
            snapshot, snapshot_created = _insert_snapshot(
                database,
                paths,
                target_id,
                payload,
                normalized,
                source_kind="live_fetch",
                http_status=http_status,
                etag=response.headers.get("ETag", ""),
                last_modified=response.headers.get("Last-Modified", ""),
                make_last_good=True,
            )
        event = None
        event_created = False
        if previous and previous["content_hash"] != snapshot["content_hash"]:
            event, event_created = create_change_event(
                database, target, previous, snapshot, simulation=False
            )
        duration_ms = int((time.monotonic() - started_monotonic) * 1000)
        with database.transaction() as connection:
            connection.execute(
                """
                UPDATE fetch_runs SET completed_at=?,status='success',http_status=?,
                    response_bytes=?,duration_ms=?,etag=?,last_modified=?,snapshot_id=?
                WHERE fetch_run_id=?
                """,
                (
                    now_iso(),
                    http_status,
                    len(payload),
                    duration_ms,
                    snapshot.get("etag", ""),
                    snapshot.get("last_modified", ""),
                    snapshot["snapshot_id"],
                    fetch_run_id,
                ),
            )
        return {
            "status": "success",
            "target_id": target_id,
            "snapshot_id": snapshot["snapshot_id"],
            "snapshot_created": snapshot_created,
            "event_id": event["event_id"] if event else None,
            "event_created": event_created,
            "content_hash": snapshot["content_hash"],
            "http_status": http_status,
            "duration_ms": duration_ms,
        }
    except (HTTPError, URLError, TimeoutError, ValueError, OSError) as error:
        duration_ms = int((time.monotonic() - started_monotonic) * 1000)
        error_code = safe_excerpt(type(error).__name__ + ":" + str(error), 240)
        with database.transaction() as connection:
            connection.execute(
                """
                UPDATE fetch_runs SET completed_at=?,status='failed',duration_ms=?,error_code=?
                WHERE fetch_run_id=?
                """,
                (now_iso(), duration_ms, error_code, fetch_run_id),
            )
        return {
            "status": "failed",
            "target_id": target_id,
            "error_code": error_code,
            "last_good_preserved": bool(previous),
            "duration_ms": duration_ms,
        }


def simulate_controlled_change(
    database: Database, paths: RuntimePaths, target_id: str
) -> tuple[dict[str, Any], bool]:
    target = _target(database, target_id)
    baseline = database.one(
        "SELECT * FROM snapshots WHERE target_id=? AND is_last_good=1 ORDER BY fetched_at DESC LIMIT 1",
        (target_id,),
    )
    if not baseline:
        raise ValueError("需要先成功抓取一份真实 last-good 快照")
    baseline_text = _read_snapshot_text(baseline)
    simulated_text = baseline_text + (
        "\n受控演练文本（非官方事实）：示例实施日期由 2026-08-01 调整为 2026-10-01。"
    )
    normalized = {
        "title": baseline.get("title", "") + " · 受控演练",
        "text": simulated_text,
        "attachments": json_load(baseline.get("attachments_json"), []),
    }
    simulated, _ = _insert_snapshot(
        database,
        paths,
        target_id,
        simulated_text.encode("utf-8"),
        normalized,
        source_kind="controlled_simulation",
        http_status=None,
        simulation=True,
        make_last_good=False,
    )
    event, created = create_change_event(
        database, target, baseline, simulated, simulation=True
    )
    if event is None:
        raise RuntimeError("受控差异未生成事件")
    return event, created


def notification_preview(database: Database, paths: RuntimePaths, event_id: str) -> dict[str, Any]:
    event = database.one(
        """
        SELECT e.*,t.name AS target_name,t.canonical_url,s.name AS source_name,
               t.products_json,t.markets_json,t.standards_json
        FROM change_events e
        JOIN monitor_targets t ON t.target_id=e.target_id
        JOIN source_entities s ON s.source_id=t.source_id
        WHERE e.event_id=?
        """,
        (event_id,),
    )
    if not event:
        raise KeyError("change_event_not_found")
    interpretation = database.one(
        "SELECT * FROM ai_interpretation_versions WHERE event_id=? ORDER BY version_no DESC LIMIT 1",
        (event_id,),
    )
    fragments = database.query(
        "SELECT * FROM change_fragments WHERE event_id=? AND noise_filtered=0 ORDER BY fragment_order",
        (event_id,),
    )
    facts = json_load(interpretation.get("facts_json") if interpretation else None, [])
    potential = json_load(
        interpretation.get("potential_impact_json") if interpretation else None, []
    )
    uncertainties = json_load(
        interpretation.get("uncertainties_json") if interpretation else None, []
    )
    human_review = json_load(
        interpretation.get("human_review_json") if interpretation else None, []
    )
    watermark = "**受控演练｜不是法规事实**\n\n" if event["simulation"] else ""
    before = fragments[0]["before_text"] if fragments else ""
    after = fragments[0]["after_text"] if fragments else ""
    markdown = "\n".join(
        [
            f"# [{event['severity']}] Compliance Watch 变化通知预览",
            "",
            watermark.rstrip(),
            f"- 事件 ID：{event_id}",
            f"- 来源：{event['source_name']}",
            f"- 监控目标：{event['target_name']}",
            f"- 官方链接：{event['canonical_url']}",
            f"- 发现时间：{event['created_at']}",
            f"- 变化类型：{event['change_type']}",
            "",
            "## 官方事实 / 可直接观察",
            *[f"- {item}" for item in facts],
            "",
            "## 更新前",
            before or "—",
            "",
            "## 更新后",
            after or "—",
            "",
            "## 潜在影响（初判）",
            *[f"- {item}" for item in potential],
            "",
            "## 当前无法确认",
            *[f"- {item}" for item in uncertainties],
            "",
            "## 建议人工确认",
            *[f"- {item}" for item in human_review],
            "",
            "> 当前仅生成本地预览；未发送飞书或邮件。",
            "",
        ]
    )
    content_hash = hashlib.sha256(markdown.encode("utf-8")).hexdigest()
    preview_path = paths.report_root / "notifications" / f"{event_id}.md"
    _atomic_private_bytes(preview_path, markdown.encode("utf-8"))
    notification_id = stable_id("cwnotify", event_id, "local_markdown", content_hash)
    with database.transaction() as connection:
        connection.execute(
            """
            INSERT OR IGNORE INTO notifications(
                notification_id,event_id,channel,target_label,content_hash,status,
                preview_path,created_at,receipt_json
            ) VALUES(?,?,?,?,?,?,?,?,?)
            """,
            (
                notification_id,
                event_id,
                "local_markdown",
                "local_preview",
                content_hash,
                "previewed",
                str(preview_path),
                now_iso(),
                json_dump({"external_write": False, "feishu_sent": False, "email_sent": False}),
            ),
        )
    return {
        "notification_id": notification_id,
        "event_id": event_id,
        "status": "previewed",
        "channel": "local_markdown",
        "content_hash": content_hash,
        "markdown": markdown,
        "external_write": False,
    }
