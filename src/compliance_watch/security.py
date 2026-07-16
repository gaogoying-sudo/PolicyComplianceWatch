"""Security boundaries shared by discovery, fetching, API, and telemetry."""

from __future__ import annotations

import hashlib
import importlib.util
import ipaddress
import os
import re
import socket
from html import unescape
from pathlib import Path
from typing import Any
from urllib.parse import SplitResult, urlsplit, urlunsplit


LEGACY_REDACTOR = Path("/Users/kaf/Documents/工作管理/scripts/credential_safety.py")
SECRET_FALLBACK = re.compile(
    r"(?i)(authorization\s*:\s*bearer\s+|(?:access[_-]?token|refresh[_-]?token|"
    r"password|secret|api[_-]?key|cookie)\s*[:=]\s*)([^\s,;&]+)"
)
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _load_redactor():
    if not LEGACY_REDACTOR.is_file():
        return None
    spec = importlib.util.spec_from_file_location("cw_credential_safety", LEGACY_REDACTOR)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return getattr(module, "redact_credentials", None)


_UPSTREAM_REDACTOR = _load_redactor()


def redact(value: Any) -> str:
    text = str(value or "")
    if _UPSTREAM_REDACTOR is not None:
        text = _UPSTREAM_REDACTOR(text)
    return SECRET_FALLBACK.sub(lambda match: f"{match.group(1)}[redacted]", text)


def safe_excerpt(value: Any, limit: int = 280) -> str:
    text = CONTROL.sub("", redact(value))
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def stable_id(prefix: str, *parts: Any, length: int = 20) -> str:
    digest = hashlib.sha256("\x1f".join(str(part) for part in parts).encode("utf-8")).hexdigest()
    return f"{prefix}_{digest[:length]}"


def ensure_private_file(path: Path) -> None:
    if path.exists():
        os.chmod(path, 0o600)


def is_public_ip(value: str) -> bool:
    address = ipaddress.ip_address(value)
    return bool(address.is_global)


def validate_https_shape(raw_url: str) -> SplitResult:
    raw_url = unescape(safe_excerpt(raw_url, limit=4096))
    parsed = urlsplit(raw_url)
    if parsed.scheme.lower() != "https":
        raise ValueError("监控目标只允许 HTTPS")
    if not parsed.hostname or parsed.username is not None or parsed.password is not None:
        raise ValueError("监控目标 URL 缺少有效主机或包含用户凭据")
    if parsed.port not in (None, 443):
        raise ValueError("监控目标只允许标准 HTTPS 端口")
    hostname = parsed.hostname.rstrip(".").lower()
    if hostname in {"localhost", "localhost.localdomain"}:
        raise ValueError("监控目标不得指向本机")
    try:
        if not is_public_ip(hostname):
            raise ValueError("监控目标不得指向私有或保留地址")
    except ValueError as exc:
        if "does not appear" not in str(exc):
            raise
    return parsed


def resolve_public_host(hostname: str) -> list[str]:
    addresses = sorted(
        {
            item[4][0]
            for item in socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
        }
    )
    if not addresses or any(not is_public_ip(address) for address in addresses):
        raise ValueError("监控目标 DNS 包含私有、保留或不可用地址")
    return addresses


def host_matches(hostname: str, official_domain: str) -> bool:
    host = hostname.rstrip(".").lower()
    official = official_domain.rstrip(".").lower()
    return host == official or host.endswith("." + official)


def canonical_https_url(raw_url: str) -> str:
    parsed = validate_https_shape(raw_url)
    hostname = parsed.hostname.rstrip(".").lower()
    netloc = hostname
    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    query_parts = []
    for pair in parsed.query.split("&") if parsed.query else []:
        key = pair.split("=", 1)[0].lower()
        if key.startswith("utm_") or key in {"fbclid", "gclid", "spm", "from", "source"}:
            continue
        query_parts.append(pair)
    return urlunsplit(("https", netloc, path, "&".join(sorted(query_parts)), ""))
