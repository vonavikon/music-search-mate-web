"""Server-side session cookies: msm_sid and msm_puid.

msm_sid: HttpOnly, SameSite=Lax, 30 days, uuid4. It is the server-side session
key (the limit ladder, web_events.session_id). It is issued on the first visit
and sticks as long as it stays valid.

msm_puid: a stable anonymous visitor id for analytics, uuid4, 365 days,
SameSite=Lax, without HttpOnly (the front end reads document.cookie and puts
puid into the /api/events envelope; it is intended as the GA4 client_id, one
to one). A browser that asks not to be tracked (the header Sec-GPC: 1 or
DNT: 1) gets no msm_puid cookie: the site promises not to collect the
behavior of such a visit, and the yearly visitor code is not needed there.
msm_sid is issued as usual: the limits and the binding of the Yes / Nope
reaction to the search rest on it. A cookie issued before the opt-out was
switched on is neither reissued nor erased. request.state.msm_puid carries a
generated value in this case too, in process memory only.
The msm_sid cookie itself is not changed. /api/health issues neither cookie:
the load balancer monitors must not spawn junk sessions and visitors.

The implementation is a pure ASGI middleware: it does not wrap the response
body, so it is safe for StreamingResponse (SSE /api/search/stream, Range
responses) and does not break background tasks. Nothing is written to disk:
the identifiers live only in the browser cookies.
"""

import os
import uuid
from http.cookies import SimpleCookie

COOKIE_NAME = "msm_sid"
COOKIE_MAX_AGE = 30 * 24 * 3600  # 30 days, in seconds

PUID_NAME = "msm_puid"
PUID_MAX_AGE = 365 * 24 * 3600   # 365 days: one visitor id for a year


def _valid_sid(value: str) -> bool:
    """The cookie must look like a uuid4 (hex or dashed): garbage is rejected."""
    if not value or len(value) > 36:
        return False
    try:
        uuid.UUID(value)
        return True
    except (ValueError, AttributeError):
        return False


def _parse_cookie(cookie_header: str, name: str) -> str | None:
    """Cookie header -> valid value of cookie name, or None."""
    try:
        jar = SimpleCookie()
        jar.load(cookie_header)
        morsel = jar.get(name)
        if morsel is None:
            return None
        value = morsel.value or ""
        return value if _valid_sid(value) else None
    except Exception:
        return None


def parse_sid(cookie_header: str) -> str | None:
    """Cookie header -> valid msm_sid, or None."""
    return _parse_cookie(cookie_header, COOKIE_NAME)


def parse_puid(cookie_header: str) -> str | None:
    """Cookie header -> valid msm_puid, or None (same uuid4 format)."""
    return _parse_cookie(cookie_header, PUID_NAME)


def asks_not_to_track(sec_gpc, dnt) -> bool:
    """The browser asks not to be tracked: header Sec-GPC: 1 or DNT: 1.

    Same rule as msmDntOff in the front end. One function for the two places
    that must read the same request identically: issuing the msm_puid cookie
    here and _dnt_off in web/app.py. Values are header bytes from the ASGI
    scope or request.headers strings; of repeated headers the first is used.
    """
    def _is_one(value) -> bool:
        if value is None:
            return False
        if isinstance(value, bytes):
            value = value.decode("latin-1", "replace")
        return value.strip() == "1"

    return _is_one(sec_gpc) or _is_one(dnt)


class SessionCookieMiddleware:
    """Put msm_sid/msm_puid into scope["state"] (read by Request.state) and
    reissue missing cookies to new sessions with Set-Cookie lines in
    response.start.

    The cookies are independent: clearing one in the browser does not reissue
    the other.
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        sid = puid = None
        sec_gpc = dnt = None
        for key, raw in scope.get("headers", []):
            # no early exit on the cookie: the opt-out headers may come after it
            if key == b"cookie":
                header = raw.decode("latin-1", "replace")
                sid = sid or parse_sid(header)
                puid = puid or parse_puid(header)
            elif key == b"sec-gpc" and sec_gpc is None:
                sec_gpc = raw
            elif key == b"dnt" and dnt is None:
                dnt = raw
        # Load balancer monitors hit /api/health constantly and must not spawn
        # junk sessions and visitors: health issues no cookie at all, puid
        # included
        is_health = scope.get("path") == "/api/health"
        if sid is None and is_health:
            scope.setdefault("state", {})["msm_sid"] = ""
            await self.app(scope, receive, send)
            return

        fresh_sid = sid is None
        if fresh_sid:
            sid = uuid.uuid4().hex
        # puid is not reissued on health (the value lives in state only) nor to
        # a browser that asks not to be tracked; there its generated value
        # lives in state only
        no_track = asks_not_to_track(sec_gpc, dnt)
        fresh_puid = puid is None and not is_health and not no_track
        if puid is None:
            puid = uuid.uuid4().hex
        # Request.state is backed by scope["state"] (Starlette >= 0.33)
        state = scope.setdefault("state", {})
        state["msm_sid"] = sid
        state["msm_puid"] = puid

        if not fresh_sid and not fresh_puid:
            await self.app(scope, receive, send)
            return

        # Secure is always on: uvicorn runs without --proxy-headers, so the
        # scheme behind the reverse proxy is always http, and real clients need
        # the cookies over https only. A local http stand (or an IP stand
        # without TLS) turns it off with WEB_COOKIE_SECURE=0.
        secure = os.getenv("WEB_COOKIE_SECURE", "1") != "0"
        suffix = "; SameSite=Lax" + ("; Secure" if secure else "")
        cookies = []
        if fresh_sid:
            cookies.append(
                f"{COOKIE_NAME}={sid}; Max-Age={COOKIE_MAX_AGE}; Path=/; "
                f"HttpOnly{suffix}")
        if fresh_puid:
            # puid without HttpOnly: the front end reads it from document.cookie
            cookies.append(
                f"{PUID_NAME}={puid}; Max-Age={PUID_MAX_AGE}; Path=/{suffix}")

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = message.setdefault("headers", [])
                for cookie in cookies:
                    headers.append((b"set-cookie", cookie.encode("latin-1")))
            await send(message)

        await self.app(scope, receive, send_wrapper)
