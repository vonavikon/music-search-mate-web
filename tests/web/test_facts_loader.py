"""Music facts in the loader of a live search.

web/static/assets/facts.json holds 1000+ bilingual music facts (ru/en)
with dictionary-style definitions filtered out. In app.js the fact line
sits next to the status inside the splash (the cover shuffle): the first
fact is shown at once, facts rotate every 10 seconds, the fact language
follows the interface language, and the rotation stops by itself when the
skeleton is gone. The facts_shown event carries {h: hash-8}, like
ghost_seen.
"""
import json
import re
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_FACTS = _ROOT / "web" / "static" / "assets" / "facts.json"
_APP_JS = (_ROOT / "web" / "static" / "app.js").read_text(encoding="utf-8")
_HTML = (_ROOT / "web" / "static" / "index.html").read_text(encoding="utf-8")


def test_facts_cache_valid_and_big():
    data = json.loads(_FACTS.read_text(encoding="utf-8"))
    assert isinstance(data, list) and len(data) >= 400
    for f in data[:200]:
        assert set(f) == {"ru", "en"}
        assert 20 <= len(f["ru"]) <= 160
        assert 20 <= len(f["en"]) <= 160


def test_facts_cache_no_long_dashes():
    """The facts have NO long dashes and no slop wording."""
    data = json.loads(_FACTS.read_text(encoding="utf-8"))
    rx = re.compile("[\u2013\u2014\u2212]")
    assert not [f for f in data if rx.search(f["ru"] + f["en"])]
    for p in ("это высшие", "один из самых", "по всему миру"):
        assert not [f for f in data if p in f["ru"].lower()]


def test_facts_cache_no_definition_style():
    data = json.loads(_FACTS.read_text(encoding="utf-8"))
    rx = re.compile(r"\s[—-]\s(это|сокращение|жанр|стиль|направление|термин)\b", re.I)
    assert not [f for f in data if rx.search(f["ru"])]


def test_front_loader_wiring():
    assert "MSM_FACTS_URL = '/assets/facts.json'" in _APP_JS
    assert "msmFactsStart()" in _APP_JS
    assert "el('span', 'msm-fact')" in _APP_JS
    assert "msm-splash-sk" in _APP_JS and "msmFactRelocate" in _APP_JS
    assert "msmFactPick" in _APP_JS and "Math.random()" in _APP_JS
    assert "msmFactShow();" in _APP_JS and "msmFactShow, 10000" in _APP_JS
    assert "4500" not in _APP_JS and ", 7000" not in _APP_JS
    assert "msmTrack('facts_shown'" in _APP_JS
    assert "lang === 'en' ? f.en : f.ru" in _APP_JS


def test_event_whitelist_and_versions():
    import web.analytics as A
    assert "facts_shown" in A.EVENT_NAMES
    assert "app.js?v=154" in _HTML and "components.css?v=133" in _HTML


def test_youtube_link_on_card():
    """A link button to the original YouTube video in the row of card
    services (Spotify, Apple Music, YouTube; one style, msm-card__svclink;
    target=_blank, noopener); the click is counted (svc_click youtube)."""
    import web.analytics as A
    assert "youtube_click" in A.EVENT_NAMES
    assert "SVG_SVC_YOUTUBE" in _APP_JS
    assert "msm-card__svclink" in _APP_JS
    assert "https://www.youtube.com/watch?v=" in _APP_JS
    assert "svc_click', { service: 'youtube' }" in _APP_JS
    html = _HTML
    assert "app.js?v=154" in html and "components.css?v=133" in html
