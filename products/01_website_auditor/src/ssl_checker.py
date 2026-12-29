"""Async SSL / TLS certificate inspector."""

from __future__ import annotations

import asyncio
import socket
import ssl
from datetime import datetime, timezone

import certifi

from .models import SSLInfo


def _check_ssl_sync(hostname: str, port: int = 443, timeout: float = 5.0) -> SSLInfo:
    ctx = ssl.create_default_context(cafile=certifi.where())
    try:
        with socket.create_connection((hostname, port), timeout=timeout) as sock:
            with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
                cert = ssock.getpeercert()
                protocol = ssock.version()

                issuer_name: str | None = None
                if cert and "issuer" in cert:
                    issuer_parts: list[str] = []
                    for rdn in cert["issuer"]:
                        for key, val in rdn:
                            if key in ("organizationName", "commonName"):
                                issuer_parts.append(val)
                    if issuer_parts:
                        issuer_name = " / ".join(dict.fromkeys(issuer_parts))

                expires_iso: str | None = None
                days_remaining: int | None = None
                if cert and "notAfter" in cert:
                    # Standard OpenSSL format: 'May 12 23:59:59 2027 GMT'
                    dt = datetime.strptime(cert["notAfter"], "%b %d %H:%M:%S %Y %Z").replace(
                        tzinfo=timezone.utc
                    )
                    expires_iso = dt.isoformat()
                    days_remaining = (dt - datetime.now(timezone.utc)).days

                valid = days_remaining is None or days_remaining >= 0
                return SSLInfo(
                    valid=valid,
                    protocol=protocol,
                    issuer=issuer_name,
                    expires_at=expires_iso,
                    days_until_expiry=days_remaining,
                    error=None if valid else "SSL certificate has expired.",
                )
    except ssl.SSLCertVerificationError as exc:
        return SSLInfo(valid=False, error=f"SSL verification failed: {exc.verify_message}")
    except (socket.timeout, TimeoutError):
        return SSLInfo(valid=False, error="SSL handshake timed out.")
    except OSError as exc:
        return SSLInfo(valid=False, error=f"SSL connection error: {exc}")


async def check_ssl(hostname: str, port: int = 443, timeout: float = 5.0) -> SSLInfo:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, _check_ssl_sync, hostname, port, timeout)
