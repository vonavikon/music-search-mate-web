"""Checks the client code (app.js, infodock.js, sounds.js) and the styles:
- with an unavailable stream the player stops after one round of errors;
- the main page keeps its own path with query and hash;
- when the stream is unavailable the "Audio unavailable" toast is shown;
- Escape returns the focus (queue button, volume popup), and after an
  inner page change the focus moves to the heading;
- a click during page loading is not lost (the latest request wins);
- on a render exception the "unavailable" block is shown and the state is
  reset;
- the reaction block is read by a screen reader as a whole, without a
  non-existent role and without aria-hidden on the rows;
- the link row at the bottom is at least 24 px high (the touch zone);
- contrast of the queue delete button, the "Don't lose it" badge and the
  button of the "unavailable" block in the dark theme;
- a corrupted localStorage (msm_now, msm_queue) does not break the
  initialization;
- small guards: a foreign // scheme, a click with a modifier key, the ?q=
  ceiling, blob release, sound deferred to the first click, the pending
  reset in the inner-page player, the empty alt of the cover;
- on a phone the header shows only the logo;
- a click on an already open inner page adds no history entry;
- pages: the toast above the player, the link row goes dim while the queue
  is open.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
STATIC = ROOT / "web" / "static"
_APP = (STATIC / "app.js").read_text(encoding="utf-8")
_DOCK = (STATIC / "infodock.js").read_text(encoding="utf-8")
_SOUNDS = (STATIC / "sounds.js").read_text(encoding="utf-8")
_COMPONENTS = (STATIC / "styles" / "components.css").read_text(encoding="utf-8")
_PLAYER = (STATIC / "styles" / "player.css").read_text(encoding="utf-8")


def _fn(src: str, start: str, end: str) -> str:
    return src[src.index(start):src.index(end, src.index(start))]


def test_queue_errors_stop_after_one_round():
    assert "    errRun: 0,\n" in _APP and "errVideoId" not in _APP
    handler = _fn(_APP, "    a.addEventListener('error', () => {", "    a.addEventListener('ended', () => {")
    assert "const total = dock.items.length + (dock.guest ? 1 : 0);" in handler
    assert "dock.errRun += 1;" in handler
    assert "if (dock.repeat !== 2 && total > 1 && dock.errRun < total) window.setTimeout(() => { dockStep(1, 'auto'); }, 600);" in handler
    playing = _fn(_APP, "    a.addEventListener('playing', () => {", "      dockEls.btnPlay.classList.remove('is-waiting');")
    assert "dock.errRun = 0;" in playing
    assert "if (by !== 'auto') dock.errRun = 0;" in _fn(_APP, "  const dockStep = (dir, by, navigate) => {", "    msmTrack(dir > 0")
    assert "if (byUser) { msmPlayUser = true; dock.errRun = 0; }" in _APP


def test_player_does_not_adopt_an_audio_that_already_failed():
    load = _fn(_APP, "  const dockLoad = (videoId, autoplay) => {", "  const dockFindStart = (videoId) => {")
    assert "if (preloader.audio.error || preloader.audio.networkState === 3) {\n        killPreloaded();\n      } else {" in load
    warm = _fn(_APP, "  const warmTrackAudio = (videoId) => {", "  let lyricsKill = null;")
    assert "if (state.seq === mySeq && state.renderEpoch === myEpoch) toast(T.playerNoAudio);" in warm


def test_main_page_remembers_its_own_address_after_boot_on_place():
    nav = _fn(_APP, "  const initInfoNav = () => {", "  const init = () => {")
    assert "const bootPath = infoPathOf(window.location.pathname);" in nav
    assert "infoMainPath = (bootPath && bootPath !== '/') ? '/' : (window.location.pathname + window.location.search + window.location.hash);" in nav


def test_escape_in_volume_popover_does_not_reach_the_global_handler():
    vol = _fn(_APP, "      const volClose = () => {", "      document.addEventListener('pointerdown', (e) => {")
    esc = _fn(_APP, "      document.addEventListener('keydown', (e) => {\n        if (e.key !== 'Escape' || e.repeat || !volWrap.classList.contains('is-open')) return;", "      }, true);\n")
    for needle in ("e.preventDefault();", "e.stopImmediatePropagation();", "volClose();", "btnVol.focus({ preventScroll: true });"):
        assert needle in esc, needle
    queue = _fn(_APP, "      if (e.key !== 'Escape' || e.repeat) return;", "    }, true);")
    assert "dockEls.btnQueue.focus({ preventScroll: true })" in queue


def test_render_failures_end_the_search_and_say_so():
    assert "    try { return await doSearchRaw(...args); } catch (e) { renderFailed(); }" in _APP
    assert "    try { return await applyResponseRaw(...args); } catch (e) { renderFailed(); }" in _APP
    failed = _fn(_APP, "  const renderFailed = () => {", "  const renderNewSearchBar = () => {")
    for needle in ("stopStatusCycle();", "splashStop();", "abortActiveRequests();", "renderAlert(T.alertUnavailable);", "resetToIdle();", "toast(T.alertUnavailable);"):
        assert needle in failed, needle


def test_navigation_clicks_during_a_load_are_remembered():
    assert "  let infoQueued = null;" in _APP
    show = _fn(_APP, "  const infoShow = async (path, push) => {", "  const infoHide = (push) => {")
    assert "    if (infoBusy) {\n      infoQueued = { path, push };\n      return;\n    }" in show
    assert show.index("infoBusy = false;") < show.index("const queued = infoQueued;\n    infoQueued = null;\n    if (queued) infoShow(queued.path, queued.push);")
    swap = _fn(_DOCK, "  var navQueued = null;\n  var swapInfo = async function (path, push) {", "  var loadScript = function (src) {")
    assert "if (navBusy) { navQueued = { path: path, push: push }; return; }" in swap
    assert "if (queued) swapInfo(queued.path, queued.push);" in swap


def test_info_page_links_ignore_modifier_keys_and_the_open_page():
    assert "if (target !== '/' && target === pathOf(window.location.pathname)) return;" in _DOCK
    wire = _fn(_APP, "  const infoWire = (sheet) => {", "  const initInfoNav = () => {")
    assert "if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;" in wire
    nav = _fn(_APP, "  const initInfoNav = () => {", "  const init = () => {")
    assert "if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;" in nav


def test_focus_and_language_after_an_in_place_page_change():
    swap = _fn(_DOCK, "  var swapInfo = async function (path, push) {", "  var loadScript = function (src) {")
    assert "var heading = document.querySelector('main.msm-page h1');" in swap
    assert "heading.focus({ preventScroll: true });" in swap
    build = _fn(_APP, "  const infoBuild = (page, path) => {", "  const infoHead = (head) => {")
    assert "page.header.lang = 'en';" in build and "page.main.lang = 'en';" in build
    assert "      ['error', function () {\n        pending = null;\n" in _DOCK


def test_reaction_block_reads_as_a_whole_for_screen_readers():
    reaction = _fn(_APP, "  const makeReaction = (text, host) => {", "  const renderCard = (tr, opts) => {")
    assert "wrap.appendChild(el('span', 'msm-offscreen', text));" in reaction
    assert "const lines = el('span', 'msm-reaction__lines');\n    lines.setAttribute('aria-hidden', 'true');" in reaction
    assert "setAttribute('role'" not in reaction and "setAttribute('aria-label'" not in reaction
    assert ".msm-reaction__lines {\n  display: block;\n}" in _COMPONENTS
    assert "role=\"text\"" not in _APP


def test_broken_storage_does_not_break_init():
    assert "if (!n || typeof n.v !== 'string' || !(n.ts > 0) || Date.now() - n.ts > NOW_TTL_MS) return null;" in _APP
    assert "dock.guest = { v: n.v, t: pickStr(n.t), a: pickStr(n.a), art: pickStr(n.art), d: Number(n.d) || 0 };" in _APP
    assert ".filter((x) => x && typeof x.v === 'string')" in _APP
    assert ".map((x) => ({ v: x.v, t: pickStr(x.t), a: pickStr(x.a), art: pickStr(x.art), d: Number(x.d) || 0 }));" in _APP
    assert "tr && typeof tr.a === 'string' ? tr.a : ''" in _APP


def test_small_fixes():
    assert "const safeUrl = (u) => (/^(https?:\\/\\/|\\/(?!\\/))/i.test(u) ? u : '');" in _APP
    assert "els.input.value = q.trim().slice(0, 150);" in _APP
    assert "lyricsKill = () => { if (dlUrl) { try { URL.revokeObjectURL(dlUrl); } catch (e) { } } };" in _APP
    assert "        const img = el('img', 'msm-pick__art');\n        img.alt = '';" in _APP
    sounds = _fn(_SOUNDS, "      if (c.state === 'suspended') {", "      playInternal(name);")
    assert "var fresh = true;" in sounds and "if (enabled && fresh) playInternal(name);" in sounds
    for page in ("about", "author", "contact", "privacy"):
        html = (STATIC / page / "index.html").read_text(encoding="utf-8")
        assert '<script src="/sounds.js?v=91" defer></script>' in html, page


def test_contrast_and_hit_area_rules():
    assert "  min-height: 24px;\n  margin-bottom: 0;\n  padding-block: 1px;" in _PLAYER
    assert "  opacity: 0.85;" in _fn(_PLAYER, ".msm-qrow__del {", ".msm-qrow__del svg {")
    for needle in ("body[data-theme=\"dark\"] .msm-reaction__tag,\nbody[data-theme=\"dark\"] .msm-gone__btn {\n  background-color: var(--msm-accent-active);\n}",
                   "body:not([data-theme=\"light\"]) .msm-reaction__tag,\n  body:not([data-theme=\"light\"]) .msm-gone__btn {"):
        assert needle in _PLAYER, needle
    assert "@media (max-width: 559px) {\n  .msm-wordmark__text {\n    display: none;\n  }\n}" in _COMPONENTS
    assert "body.msm-hasq:not(.msm-dock-mini) .msm-toast {\n  --msm-toast-lift: calc(124px + env(safe-area-inset-bottom));\n}" in _COMPONENTS
    assert "body.msm-queue-open .msm-pagelinks,\nbody.msm-queue-open .msm-version {\n  opacity: 0;\n  pointer-events: none;\n}" in _COMPONENTS
