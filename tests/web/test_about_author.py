"""The author page /author: the author card as a separate "Author" page with
a photo, role, city and biography. /about tells about the service and links
to the author page."""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import web.app as web_app

STATIC = Path(__file__).resolve().parents[2] / "web" / "static"
LINKS = {
    "GitHub": "https://github.com/vonavikon",
    "LinkedIn": "https://www.linkedin.com/in/theconstanta/",
    "Telegram bot": "https://t.me/music_search_mate_bot",
    "Email": "mailto:workwithkonstantin@gmail.com",
}
CARD_LINES = ("Konstantin Ivanov", "Product Manager", "Saint Petersburg",
              "I am IT Enthusiast. I am seeking knowledge and wisdom to bring "
              "the world closer to the Noon of the 22nd century.")


@pytest.fixture
def client(monkeypatch):
    for k, v in {"BOT_TOKEN": "test-token", "BOTHUB_API_KEY": "", "LASTFM_API_KEY": ""}.items():
        monkeypatch.setenv(k, v)
    with TestClient(web_app.create_app()) as c:
        yield c


def test_author_page_is_a_track_card(client):
    r = client.get("/author")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert '<title>Author | Music Search Mate</title>' in r.text
    assert '<link rel="canonical" href="https://musicsearchmate.pro/author">' in r.text
    assert '<article class="msm-card msm-card_layb" aria-labelledby="author-name">' in r.text
    assert 'id="author-name">Konstantin Ivanov</h2>' in r.text
    for line in CARD_LINES:
        assert line in r.text, line
    assert 'class="msm-card__fact is-collapsed"' in r.text
    assert 'aria-controls="author-fact-text"' in r.text


def test_author_card_has_one_fun_fact(client):
    """Checks that the author card holds exactly one fact (a personal one,
    about aphorisms); the sentences saying that the service began as a
    Telegram bot are absent from both the HTML and its markdown twin."""
    html = client.get("/author").text
    assert html.count('<span class="msm-card__fact-p">') == 1
    assert "The service began as a Telegram bot." not in html
    assert "The site came later" not in html
    fact = "I have kept a collection of aphorisms for many years and copy them out by hand with my right hand (I am left-handed)."
    assert fact in html
    md = " ".join((STATIC / "author.md").read_text(encoding="utf-8").split())
    assert "collection of aphorisms for many years and copy them out by hand with my right hand (I am left-handed)" in md
    assert "Fun fact: the service began as a Telegram bot" not in md


def test_author_card_links(client):
    html = client.get("/author").text
    got = dict(re.findall(r'<a class="msm-author-link" href="([^"]+)"(?: rel="noopener")? aria-label="([^"]+)">', html))
    assert {v: k for k, v in got.items()} == LINKS


def test_author_card_cover_is_the_photo(client):
    """The cover: the author's photograph, square and of web size (640 px is
    enough for a retina screen, the weight is under 200 KB)."""
    html = client.get("/author").text
    cover = re.search(r'<div class="msm-card__artbox"><img class="msm-card__art is-ready" src="([^"]+)"', html)
    assert cover and cover.group(1) == "/assets/author.jpg?v=1"
    photo = STATIC / "assets" / "author.jpg"
    assert photo.is_file() and photo.stat().st_size < 200_000
    assert photo.read_bytes()[:2] == b"\xff\xd8"
    assert client.get("/assets/author.jpg").status_code == 200


def test_author_md_lists_the_same_links():
    md = (STATIC / "author.md").read_text(encoding="utf-8")
    for href in LINKS.values():
        assert f"]({href})" in md, href
    for line in CARD_LINES[:3]:
        assert line in md, line


def test_about_links_to_the_author_page_and_keeps_no_card(client):
    r = client.get("/about")
    assert r.status_code == 200
    assert '<a href="/author">About the author</a>' in r.text
    assert "msm-author-card" not in r.text and "author.jpg" not in r.text
    md = (STATIC / "about.md").read_text(encoding="utf-8")
    assert "[author page](/author)" in md


def test_every_info_page_links_the_author_page():
    """The link to the author is present on every page; on the inner pages it
    is the same bilingual link as on the main one."""
    for page in ("about", "contact", "privacy", "author"):
        html = (STATIC / page / "index.html").read_text(encoding="utf-8")
        assert '<a href="/author"><span class="msm-info-ru" lang="ru">Автор</span><span class="msm-info-en" lang="en">Author</span></a>' in html, page
    home = (STATIC / "index.html").read_text(encoding="utf-8")
    assert '<a href="/author"><span class="msm-info-ru" lang="ru">Автор</span><span class="msm-info-en" lang="en">Author</span></a>' in home


def test_fact_toggle_lives_in_the_info_page_script():
    js = (STATIC / "infopage.js").read_text(encoding="utf-8")
    assert "fact.classList.toggle('is-collapsed')" in js
    assert "setAttribute('aria-expanded'" in js
    for page in ("about", "contact", "privacy", "author"):
        html = (STATIC / page / "index.html").read_text(encoding="utf-8")
        assert "infopage.js?v=4" in html and "infodock.js?v=6" in html and "sounds.js?v=91" in html, page


def test_sitemap_has_the_russian_address_and_the_author(client):
    sitemap = client.get("/sitemap.xml").text
    assert "<loc>https://musicsearchmate.pro/ru</loc>" in sitemap
    assert "<loc>https://musicsearchmate.pro/author</loc>" in sitemap


def test_author_page_has_no_note_under_the_card():
    """Checks that there is no note with contact options under the author card:
    the contact options stay as buttons on the card and as a line in the
    markdown twin."""
    html = (STATIC / "author" / "index.html").read_text(encoding="utf-8")
    assert "msm-author-note" not in html and "quickest way" not in html
    assert "https://t.me/music_search_mate_bot" in html and "mailto:workwithkonstantin@gmail.com" in html
    md = (STATIC / "author.md").read_text(encoding="utf-8")
    assert "quickest way" not in md

