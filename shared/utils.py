"""Shared URL normalization and SSRF safety utilities for JOTRIX."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata.goog",
    "169.254.169.254",
}


def normalize_target_url(raw: str) -> tuple[str, str]:
    """Normalize a raw domain or URL into (https_url, clean_hostname).

    Raises ValueError if the input is empty or structurally invalid.
    """
    value = (raw or "").strip()
    if not value:
        raise ValueError("Empty URL or domain provided.")

    if "://" not in value:
        value = f"https://{value}"

    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Unsupported URL scheme: {parsed.scheme}")

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname or "." not in hostname:
        raise ValueError(f"Invalid public domain/hostname: {raw}")

    if hostname in BLOCKED_HOSTNAMES or hostname.endswith((".local", ".internal", ".localhost")):
        raise ValueError(f"Blocked internal hostname: {hostname}")

    # Strip default ports for canonical representation
    netloc = hostname
    if parsed.port and not (
        (parsed.scheme == "http" and parsed.port == 80)
        or (parsed.scheme == "https" and parsed.port == 443)
    ):
        netloc = f"{hostname}:{parsed.port}"

    path = parsed.path or ""
    canonical = f"{parsed.scheme}://{netloc}{path}"
    if parsed.query:
        canonical = f"{canonical}?{parsed.query}"

    return canonical, hostname


def assert_public_hostname(hostname: str) -> None:
    """Resolve hostname and reject private/loopback/link-local/reserved IP ranges (SSRF guard)."""
    lower = hostname.lower().rstrip(".")
    if lower in BLOCKED_HOSTNAMES or lower.endswith((".local", ".internal", ".localhost")):
        raise ValueError(f"Blocked internal hostname: {hostname}")

    try:
        ip_obj = ipaddress.ip_address(lower)
        if not ip_obj.is_global:
            raise ValueError(f"Non-public IP address blocked: {lower}")
        return
    except ValueError as exc:
        if "Non-public IP address blocked" in str(exc):
            raise

    try:
        infos = socket.getaddrinfo(lower, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise ValueError(f"DNS resolution failed for {hostname}: {exc}") from exc

    for info in infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        ip_str = sockaddr[0]
        ip_obj = ipaddress.ip_address(ip_str)
        if (
            ip_obj.is_private
            or ip_obj.is_loopback
            or ip_obj.is_link_local
            or ip_obj.is_multicast
            or ip_obj.is_reserved
            or ip_obj.is_unspecified
        ):
            raise ValueError(f"Hostname {hostname} resolves to non-public IP {ip_str}")
