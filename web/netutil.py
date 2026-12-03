"""Network helpers of the web layer: trusted proxies and the real client IP.

Shared by web/app.py and web/honeypot.py. The logic lives here, with no
dependency on the FastAPI application, to avoid an import cycle.

uvicorn runs without --proxy-headers, so this logic is the only source of the
client IP. A direct peer outside the trusted set has its XFF ignored (spoofed
data). A trusted peer (reverse proxy) has the rightmost XFF entry taken that
is not itself trusted. CIDR entries cover a whole container network with one
record.
"""
from __future__ import annotations

import ipaddress


class TrustedProxies:
    """Set of trusted peers: exact IPs and/or subnets (CIDR).

    Supports `in` for IPv4/IPv6 strings. Malformed entries are skipped during
    parsing: a broken env value must not crash the site.
    """

    __slots__ = ("_ips", "_nets")

    def __init__(self, raw: str | None):
        self._ips: frozenset[str] = frozenset()
        nets: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
        ips: list[str] = []
        for item in (raw or "").split(","):
            item = item.strip()
            if not item:
                continue
            try:
                nets.append(ipaddress.ip_network(item, strict=False))
            except ValueError:
                ips.append(item)  # neither network nor IP: compared as a plain string
        self._ips = frozenset(ips)
        self._nets = tuple(nets)

    def __contains__(self, peer: str) -> bool:
        if peer in self._ips:
            return True
        try:
            addr = ipaddress.ip_address(peer)
        except ValueError:
            return False
        return any(addr in net for net in self._nets)

    def __bool__(self) -> bool:
        return bool(self._ips or self._nets)


def client_ip(peer: str, xff: str, trusted: TrustedProxies) -> str:
    """Client IP by the "rightmost untrusted XFF" rule.

    A proxy appends the real client on the right; everything to the left may
    have been written by the sender. A direct peer outside `trusted` has its
    XFF ignored.
    """
    if not xff or peer not in trusted:
        return peer
    for ip in reversed([p.strip() for p in xff.split(",") if p.strip()]):
        if ip not in trusted:
            return ip
    return peer


_BAD_CTRL_RE = None  # compiled lazily below (the module avoids extra imports)


def sanitize_text_item(item: str, max_len: int = 120) -> str:
    """Sanitize a clarification item (excluded_artist/title) before the engine.

    Removes C0/DEL control characters and Unicode format characters (Cf:
    ZWSP, RLM, RLO, BOM and the like) and cuts the result to max_len. An
    empty result means the item is dropped (the caller checks).

    Names and artists go into LLM prompts (the sonar ladder of from_source),
    so invisible inserts and control characters are not allowed. The Cf
    cleanup matches the q check in web/app.py (_has_bad_text_chars), but here
    the text is cleaned instead of rejected, so a legitimate name passes the
    filter intact.
    """
    import re
    import unicodedata
    global _BAD_CTRL_RE
    if _BAD_CTRL_RE is None:
        _BAD_CTRL_RE = re.compile(r"[\x00-\x1f\x7f]")
    cleaned = _BAD_CTRL_RE.sub("", item or "")
    cleaned = "".join(
        ch for ch in cleaned if unicodedata.category(ch) != "Cf")
    cleaned = " ".join(cleaned.split())
    return cleaned.strip()[:max_len]
