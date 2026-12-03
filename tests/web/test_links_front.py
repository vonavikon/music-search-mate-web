"""A link to a track of another platform in the search field, the page side.

The behavior in the browser is not checked here. What is checked is the ties
that hold the joint with the server: the shape of the request to /api/resolve,
the recognition of links and look-alike hosts, the link to the platform in
place of the YouTube button, the analytics event without the address, the
"track unavailable" block under the search field."""
import re
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_SRC = (_ROOT / "web" / "static" / "app.js").read_text(encoding="utf-8")
_CSS = (_ROOT / "web" / "static" / "styles" / "player.css").read_text(encoding="utf-8")


def _fn(name: str, until: str) -> str:
    start = _SRC.index(f"const {name} = ")
    return _SRC[start:_SRC.index(until, start)]


def test_link_detection_and_the_vk_audio_exception():
    """Platforms: SoundCloud, Bandcamp, VK (the scheme and www are optional,
    any subdomain). VK music is not opened by the engine: such a link is
    recognized separately and does not go to the server."""
    link = _fn("trackLinkFromQuery", "\n  const safeUrl")
    assert "kind: 'vk-audio'" in link and "kind: 'link', url:" in link
    assert "if (VK_AUDIO_RX.test(raw)) return { ok: false, kind: 'vk-audio' };" in link
    assert "soundcloud\\.com|bandcamp\\.com|vk\\.com|vk\\.ru|vk\\.video|music\\.vk\\.com" in _SRC
    # the host must end with the platform name, a slash follows it
    assert re.search(r"\(\?:soundcloud\\\.com\|bandcamp\\\.com\|vk\\\.com\|vk\\\.ru\|vk\\\.video\|music\\\.vk\\\.com\)\\/\\S\*", _SRC)
    # a YouTube link stays on its own path (by the video id)
    assert "{ ok: true, id: m[1] }" in link
    assert "kind: 'platform'" not in link


def test_submit_sends_the_link_as_url():
    """The link travels the same path as a video, but the server gets url
    instead of video_id; on a failure the link itself stays in the field."""
    handler = _SRC[_SRC.index("  const initSearchForm = () => {"):]
    handler = handler[:handler.index("    els.clear.addEventListener")]
    assert "link.kind === 'vk-audio' ? T.linkVkAudio : T.linkNotTrack" in handler
    assert "msmTrack('link_unsupported', { kind: link.kind })" in handler
    assert "url: link.url || '', fieldQuery: link.url ? q : ''," in handler
    resolve = _fn("deepLinkResolve", "\n  const ")     # up to the next definition of the same level
    assert "const linkUrl = absUrl(pickStr(opts && opts.url));" in resolve
    assert "? { url: linkUrl, q: q, lang: lang }" in resolve
    assert ": { video_id: videoId, q: q, lang: lang })," in resolve
    assert "if (videoId) warmTrackAudio(videoId);" in resolve      # the id is learned from the response
    assert "if (linkUrl) msmTrack('link_open', { platform: linkPlatform(res.j.card) || 'other' });" in resolve


def test_platform_link_sits_where_the_youtube_button_was():
    """On a link card the YouTube button gives way to the link to the track
    page on the platform: the same row, the same button, a new tab, noopener;
    the address is taken only as a full http(s), without a relative path and
    javascript:."""
    card = _SRC[_SRC.index("    const openLabel = linkPlatformLabel(tr.platform);"):]
    card = card[:card.index("    wrap.appendChild(spot);")]
    assert "if (openLabel && tr.pageUrl) {" in card
    assert "origin.href = tr.pageUrl;" in card
    assert "origin.target = '_blank';" in card
    assert "origin.rel = 'noopener noreferrer';" in card
    assert "msmTrack('svc_click', { service: tr.platform })" in card
    assert "const absUrl = (u) => (/^https?:\\/\\//i.test(u) ? u : '');" in _SRC
    labels = _SRC[_SRC.index("svcSoundcloud:"):_SRC.index("svcVk:")]
    assert "«Открыть" not in labels
    assert "'Открыть на SoundCloud'" in _SRC and "'Open on SoundCloud'" in _SRC
    assert "'Открыть на Bandcamp'" in _SRC and "'Open on Bandcamp'" in _SRC
    assert "'Открыть на VK'" in _SRC and "'Open on VK'" in _SRC


def test_gone_block_lives_in_the_hero_under_the_search():
    """The "track unavailable" block (a broken share link, a dead link in the
    field) stands in the hero under the search field and is removed by a new
    search. The idle rule reaches only the main of the application itself."""
    gone = _fn("renderGoneBlock", "\n  const deepLinkGone")
    assert "body.appendChild(el('p', 'msm-gone__title', headline || T.goneTitle));" in gone
    assert "heroGoneClear();\n    els.form.insertAdjacentElement('afterend', box);" in gone
    clear = _fn("clearResults", "\n  const renderAlert")
    assert "heroGoneClear();" in clear
    assert ".msm-hero[data-state=\"idle\"] > .msm-gone { margin-top: 14px; margin-bottom: auto; }" in _CSS
    assert ".msm-hero:not([data-state=\"idle\"]) > .msm-gone { display: none; }" in _CSS
    assert "body[data-state=\"idle\"] > main .msm-results { display: none; }" in _CSS


def test_vk_audio_text_in_both_languages():
    assert "Трек из VK по ссылке открыть не получится" in _SRC
    assert "VK does not share its music without signing in" in _SRC


def test_link_card_has_the_like_button_and_no_miss_button():
    """The card of a link to a platform: the Yes button only, without Nope.
    The link is opened for the sake of this track, and the queue holds only
    marked tracks: without the button the track from the link could not be
    saved. The flag reaches the card when the link is opened and when
    returning to it with the back/forward buttons."""
    assert "state.likeOnlyView = !!(opts && opts.entry === 'link');" in _SRC
    assert "still: true, settled: !!(opts && opts.settled), likeOnly: state.likeOnlyView," in _SRC
    assert "likeOnly: state.likeOnlyView, still: true" in _SRC
    assert "const likeOnly = !!opts.likeOnly;" in _SRC
    assert "if (!settled || likeOnly) {\n      stage = el('div', 'msm-stage');" in _SRC
    assert "if (!likeOnly) missFlank = makeFlank(missBtn, 'msm-stage__flank_miss');" in _SRC
    assert "if (missFlank) stage.appendChild(missFlank);" in _SRC


def test_every_use_of_the_miss_flank_survives_its_absence():
    """Without the Nope wrapper the variable stays empty: every access to it is guarded."""
    bare = [line.strip() for line in _SRC.splitlines()
            if "missFlank." in line and "if (missFlank)" not in line]
    assert bare == [], bare
