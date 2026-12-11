"""Unified SSRF-safe outbound HTTP client with DNS-pinning, peer IP verification, and manual redirect validation."""

from __future__ import annotations

import ipaddress
import socket
import urllib.parse
from typing import Any, Dict, List, Optional, Set, Tuple

import httpcore
import httpx


class UnsafeURLError(ValueError):
    """Raised when an outbound URL violates SSRF / scheme / port / public-IP policy."""


_FORBIDDEN_HOSTS = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata",
    "instance-data",
}

_FORBIDDEN_HOST_SUFFIXES = (
    ".localhost",
    ".local",
    ".internal",
    ".home.arpa",
)


def _is_global_public_ip(ip_str: str) -> bool:
    try:
        # Strip IPv6 scope ID if present (e.g. fe80::1%eth0)
        clean = (ip_str or "").split("%", 1)[0].strip()
        ip = ipaddress.ip_address(clean)
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        if (
            not ip.is_global
            or ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_multicast
            or ip.is_reserved
            or ip.is_unspecified
        ):
            return False
        # Explicitly block CGNAT 100.64.0.0/10 (RFC 6598) even if older Python flags vary
        if isinstance(ip, ipaddress.IPv4Address) and ip in ipaddress.ip_network("100.64.0.0/10"):
            return False
        return True
    except Exception:
        return False


def resolve_and_validate_host(host: str, port: int) -> List[str]:
    """Resolve DNS and ensure EVERY returned IP is a globally routable public IP (IPv4 sorted first)."""
    h = (host or "").strip().lower().rstrip(".")
    if not h or h in _FORBIDDEN_HOSTS or any(h.endswith(sfx) for sfx in _FORBIDDEN_HOST_SUFFIXES):
        raise UnsafeURLError("禁止访问本地或内网主机名")

    # Direct IP literal check
    try:
        ipaddress.ip_address(h.strip("[]"))
        if not _is_global_public_ip(h.strip("[]")):
            raise UnsafeURLError("禁止访问私网、回环或保留 IP 地址")
        return [h.strip("[]")]
    except ValueError as exc:
        if isinstance(exc, UnsafeURLError):
            raise

    try:
        infos = socket.getaddrinfo(h, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise UnsafeURLError(f"目标域名解析失败: {exc}") from exc

    if not infos:
        raise UnsafeURLError("目标域名未解析到有效地址")

    v4_ips: List[str] = []
    v6_ips: List[str] = []
    seen: Set[str] = set()
    for info in infos:
        ip_s = str(info[4][0])
        if not _is_global_public_ip(ip_s):
            raise UnsafeURLError("目标域名解析到非公网 IP，已拦截")
        if ip_s not in seen:
            seen.add(ip_s)
            if ":" in ip_s:
                v6_ips.append(ip_s)
            else:
                v4_ips.append(ip_s)
    return v4_ips + v6_ips


def validate_public_url(
    url: str,
    *,
    allow_http: bool = False,
    allowed_ports: Optional[Set[int]] = None,
) -> Tuple[str, str, int, List[str]]:
    """Validate URL scheme, credentials, port whitelist, hostname, and resolved public IPs."""
    raw = (url or "").strip()
    if not raw or len(raw) > 2048:
        raise UnsafeURLError("目标 URL 为空或超出长度限制")

    parsed = urllib.parse.urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    allowed_schemes = {"http", "https"} if allow_http else {"https"}
    if scheme not in allowed_schemes:
        raise UnsafeURLError("仅允许使用 HTTPS 公网地址" if not allow_http else "仅允许 http/https 公网地址")

    if parsed.username or parsed.password:
        raise UnsafeURLError("禁止在 URL 中嵌入认证凭据")

    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise UnsafeURLError("目标 URL 缺少有效主机名")

    try:
        port = parsed.port or (443 if scheme == "https" else 80)
    except ValueError as exc:
        raise UnsafeURLError("目标 URL 端口非法") from exc

    ports = allowed_ports if allowed_ports is not None else ({80, 443} if allow_http else {443})
    if port not in ports:
        raise UnsafeURLError(f"目标端口 {port} 不在允许白名单内")

    ips = resolve_and_validate_host(host, port)
    return raw, host, port, ips


def is_safe_public_url(
    url: str,
    *,
    allow_http: bool = True,
    allowed_ports: Optional[Set[int]] = None,
) -> bool:
    try:
        validate_public_url(url, allow_http=allow_http, allowed_ports=allowed_ports)
        return True
    except UnsafeURLError:
        return False


class _PinnedPublicBackend(httpcore.AsyncNetworkBackend):
    """Connects only to validated public IPs and re-verifies the connected peer IP against DNS rebinding."""

    def __init__(
        self,
        inner: httpcore.AsyncNetworkBackend,
        *,
        allow_http: bool = False,
        allowed_ports: Optional[Set[int]] = None,
    ) -> None:
        self._inner = inner
        self._allow_http = allow_http
        self._allowed_ports = allowed_ports

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: Optional[float] = None,
        local_address: Optional[str] = None,
        socket_options: Any = None,
    ) -> httpcore.AsyncNetworkStream:
        ports = self._allowed_ports if self._allowed_ports is not None else ({80, 443} if self._allow_http else {443})
        if port not in ports:
            raise UnsafeURLError(f"禁止连接非允许端口: {port}")
        ips = resolve_and_validate_host(host, port)
        last_exc: Optional[Exception] = None
        for ip_addr in ips[:3]:
            try:
                stream = await self._inner.connect_tcp(
                    host=ip_addr,
                    port=port,
                    timeout=timeout,
                    local_address=local_address,
                    socket_options=socket_options,
                )
            except Exception as exc:
                last_exc = exc
                continue
            peer = stream.get_extra_info("server_addr") or stream.get_extra_info("peername")
            if not peer:
                sock = stream.get_extra_info("socket")
                if sock is not None:
                    try:
                        peer = sock.getpeername()
                    except Exception:
                        peer = None
            if not peer or not _is_global_public_ip(str(peer[0])):
                await stream.aclose()
                raise UnsafeURLError("实际建立连接的对端 IP 非公网地址，已中断")
            return stream
        if last_exc is not None:
            raise last_exc
        raise UnsafeURLError("无法连接到已校验的公网地址")

    async def connect_unix_socket(
        self,
        path: str,
        timeout: Optional[float] = None,
        socket_options: Any = None,
    ) -> httpcore.AsyncNetworkStream:
        raise UnsafeURLError("禁止访问本地 Unix Socket")

    async def sleep(self, seconds: float) -> None:
        await self._inner.sleep(seconds)


def build_safe_async_client(
    *,
    timeout: float = 15.0,
    headers: Optional[Dict[str, str]] = None,
    allow_http: bool = False,
    allowed_ports: Optional[Set[int]] = None,
) -> httpx.AsyncClient:
    """Create an httpx.AsyncClient with redirects disabled, env proxies disabled, and DNS-pinned public IP enforcement."""
    transport = httpx.AsyncHTTPTransport(retries=0)
    transport._pool._network_backend = _PinnedPublicBackend(
        transport._pool._network_backend,
        allow_http=allow_http,
        allowed_ports=allowed_ports,
    )
    return httpx.AsyncClient(
        transport=transport,
        timeout=timeout,
        headers=headers,
        follow_redirects=False,
        trust_env=False,
    )


async def _read_bounded_response(resp: httpx.Response, max_bytes: int) -> bytes:
    chunks: List[bytes] = []
    total = 0
    async for chunk in resp.aiter_bytes():
        total += len(chunk)
        if total > max_bytes:
            raise UnsafeURLError("目标响应体积超出安全上限")
        chunks.append(chunk)
    return b"".join(chunks)


async def safe_fetch_get(
    url: str,
    *,
    timeout: float = 14.0,
    headers: Optional[Dict[str, str]] = None,
    allow_http: bool = True,
    allowed_ports: Optional[Set[int]] = None,
    max_redirects: int = 5,
    max_bytes: int = 5_000_000,
) -> Tuple[int, Dict[str, str], bytes, str]:
    """Perform a GET request validating every redirect hop and capping response size."""
    current = (url or "").strip()
    async with build_safe_async_client(
        timeout=timeout,
        headers=headers,
        allow_http=allow_http,
        allowed_ports=allowed_ports,
    ) as client:
        for _ in range(max_redirects + 1):
            validate_public_url(current, allow_http=allow_http, allowed_ports=allowed_ports)
            async with client.stream("GET", current) as resp:
                if resp.status_code in (301, 302, 303, 307, 308):
                    loc = (resp.headers.get("location") or "").strip()
                    if not loc:
                        return resp.status_code, dict(resp.headers), b"", current
                    current = urllib.parse.urljoin(current, loc)
                    continue
                body = await _read_bounded_response(resp, max_bytes=max_bytes)
                return resp.status_code, dict(resp.headers), body, current
    raise UnsafeURLError("重定向次数过多，已中止请求")


async def safe_post_json(
    url: str,
    *,
    headers: Dict[str, str],
    json_body: Dict[str, Any],
    timeout: float = 25.0,
    max_bytes: int = 2_000_000,
) -> Tuple[int, Dict[str, str], bytes]:
    """Perform an HTTPS-only, port-443-only, no-redirect JSON POST to a validated public endpoint."""
    validate_public_url(url, allow_http=False, allowed_ports={443})
    async with build_safe_async_client(timeout=timeout, allow_http=False, allowed_ports={443}) as client:
        async with client.stream("POST", url, headers=headers, json=json_body) as resp:
            if resp.status_code in (301, 302, 303, 307, 308):
                raise UnsafeURLError("安全策略禁止自定义 API 地址发生 HTTP 重定向")
            body = await _read_bounded_response(resp, max_bytes=max_bytes)
            return resp.status_code, dict(resp.headers), body
