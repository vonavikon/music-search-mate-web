"""User-agent classification for web analytics.

The User-Agent header is the only signal available at first contact: the
web_visits row gets ua_class/is_bot/bot_reason before the first event, and
product metrics are later cut by is_bot. Bots are not blocked, only labeled.

Privacy: the raw UA is never written to analytics, only the digest
sha1(ua)[:40], which is comparable across visits and cannot be reversed.

Patterns are substrings matched against the lowercased UA. Class order
matters: the first match wins. The data is a single tuple below; a new entry
is one more string, the code stays as is.
"""
import hashlib

# Classes:
#   search_bot: search engine crawlers (indexing, legitimate traffic, not people);
#   social_bot: link preview crawlers of messengers and social networks (OG tags, /?v=&q=);
#   ai_bot:     LLM training and search crawlers;
#   seo_bot:    commercial SEO crawlers;
#   library:    HTTP libraries and console clients (scripts, not browsers);
#   headless:   headless and automated browsers (scrapers).
UA_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("search_bot", (
        "googlebot", "bingbot", "yandexbot", "duckduck", "baiduspider",
        "applebot", "petalbot", "slurp", "sogou",
    )),
    ("social_bot", (
        "facebookexternalhit", "telegrambot", "whatsapp", "slackbot",
        "discordbot", "skypeuripreview", "twitterbot", "viber",
    )),
    ("ai_bot", (
        "gptbot", "oai-searchbot", "chatgpt-user", "claudebot",
        "perplexitybot", "bytespider", "ccbot", "amazonbot", "google-other",
        "anthropic-ai",
    )),
    ("seo_bot", (
        "ahrefsbot", "semrushbot", "mj12bot", "dotbot", "dataforseobot",
        "screaming frog",
    )),
    ("library", (
        "python-requests", "curl/", "go-http-client", "wget", "axios",
        "node-fetch", "java/", "okhttp", "libwww-perl", "postmanruntime",
        "httpclient",
    )),
    ("headless", (
        "headlesschrome", "phantomjs", "puppeteer", "playwright", "electron",
    )),
)

# every labeled class counts as a bot in product metrics
BOT_CLASSES = frozenset(cls for cls, _ in UA_PATTERNS)


def ua_digest(ua: str | None) -> str:
    """sha1(UA)[:40]: stable digest used instead of the raw string."""
    return hashlib.sha1((ua or "").encode("utf-8", "replace")).hexdigest()[:40]


def classify_ua(ua: str | None) -> tuple[str, bool, str | None]:
    """User-Agent -> (ua_class, is_bot, reason).

    reason is non-empty only for bots, in the form "ua:<class>", which tells a
    UA-based reason apart from behavioral scoring (web/insights.py,
    behavior_sweep). An empty UA is classified as unknown and not a bot: both
    monitors and broken clients send it, and the behavioral layer handles the
    rest. An unrecognized UA of a live browser gets the class "browser" with
    is_bot=False.
    """
    ua_l = (ua or "").strip().lower()
    if not ua_l:
        return "unknown", False, None
    for cls, patterns in UA_PATTERNS:
        for pattern in patterns:
            if pattern in ua_l:
                return cls, True, f"ua:{cls}"
    return "browser", False, None
