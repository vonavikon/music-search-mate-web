"""Card and dock animations: the room for the lyrics text is taken when the
card appears, the status chip does not jump at the start of a search and
does not go out when the splash flies away, and closing the «Поделиться»
panel (RU: "Share"), a dialog and a queue row mirrors the opening.

Checked here is the construction and that it is wired into the right
places."""

import pathlib

STATIC = pathlib.Path(__file__).resolve().parents[2] / "web" / "static"
_APP = (STATIC / "app.js").read_text(encoding="utf-8")
_CSS = (STATIC / "styles" / "components.css").read_text(encoding="utf-8")
_PLAYER = (STATIC / "styles" / "player.css").read_text(encoding="utf-8")
PAGES = ("index.html", "about/index.html", "author/index.html", "contact/index.html", "privacy/index.html")


def _fn(src, start, end):
    at = src.index(start)
    return src[at:src.index(end, at)]


def _body(src, start):
    at = src.index(start)
    return src[at:src.index("\n  };\n", at) + len("\n  };\n")]


def test_lyrics_column_is_reserved_with_the_card():
    attach = _fn(_APP, "  const attachLyrics = (tr, card, playerBox, anchor) => {", "  const buildShareBtn = (tr, anchor) => {")
    assert "card.classList.add('lyrics-slot');" in attach
    assert "const ph = el('div', 'msm-card__lyrics_slot');" in attach
    assert "ph.setAttribute('aria-hidden', 'true');" in attach
    assert "card.insertBefore(ph, anchor || null);" in attach
    assert attach.index("slotPending = true;") < attach.index("lyricsFetch(key, qs)") < attach.index("}).then(slotSettle, slotSettle);")
    mount = _fn(attach, "    const mount = (synced, plain) => {", "    if (state.lastLyrics && state.lastLyrics.key === key")
    assert "slotPending = false;\n      slotDrop();" in mount
    settle = _fn(attach, "    const slotSettle = () => {", "    lyricsFetch(key, qs)")
    assert "slotDrop();\n      card.classList.add('lyrics-empty');" in settle
    block_at = _CSS.index("@media (min-width: 1040px) {\n  .msm-card.lyrics-slot:not(.has-lyrics) {")
    block = _CSS[block_at:_CSS.index("\n}\n", block_at)]
    for needle in (".msm-card.lyrics-slot:not(.has-lyrics) {",
                   "--msm-lyrics-col: 340px;",
                   "max-width: 1104px;",
                   ".msm-card.lyrics-slot:not(.has-lyrics) > .msm-btn_share {",
                   ".msm-card.lyrics-slot:not(.has-lyrics) > .msm-card__svcrow {",
                   ".msm-card.lyrics-slot > .msm-card__lyrics_slot {\n    position: absolute;",
                   ".msm-card.lyrics-slot > .msm-card__lyrics {\n    animation: none;\n  }"):
        assert needle in block, needle
    assert _CSS.index(".msm-card__lyrics_slot {\n  display: none;\n}") < block_at
    for needle in ("body[data-state=\"results\"] .msm-page:has(.msm-card.lyrics-slot) {\n    max-width: 1296px;",
                   "body[data-state=\"results\"]:has(.msm-card.lyrics-slot) .msm-top {\n    max-width: 1084px;",
                   "body[data-state=\"results\"]:has(.msm-card.lyrics-slot) .msm-history {\n    max-width: 1084px;",
                   ".msm-stage:has(> .msm-card.lyrics-slot) {\n    grid-template-columns: auto minmax(0, 1104px) auto;",
                   ".msm-card.lyrics-slot:not(.has-lyrics) > .msm-card__svcrow_alone {"):
        assert needle in _CSS, needle
    # the placeholder does not carry the class of the real block: otherwise mount would decide the text is already in place
    assert "el('div', 'msm-card__lyrics msm-card__lyrics_slot')" not in _APP


def test_status_chip_waits_for_the_splash_and_stays_in_the_leaving_one():
    set_status = _fn(_APP, "  const setStatus = (txt) => {", "  const MSM_FACTS_URL = ")
    assert "if (splash.statusHold) { splash.pendingStatus = txt; return; }" in set_status
    clear = _fn(_APP, "  const statusInExitingSplash = () => {", "  const setStatus = (txt) => {")
    assert "const statusClear = () => {\n    if (statusInExitingSplash()) return;" in clear
    assert "cls.contains('is-out') || cls && cls.contains('is-yield')" in clear
    release = _body(_APP, "  const splashStatusRelease = (node) => {")
    assert "if (!node || !st || st.parentNode !== node) return false;" in release
    stop = _fn(_APP, "  const stopStatusCycle = () => {", "  const STAGE_FALLBACK_RX")
    assert "statusClear();" in stop and "els.status.textContent = '';" not in stop
    start = _fn(_APP, "  const splashStart = () => {", "  const initSplash = () => {")
    assert start.index("splash.statusHold = false;") < start.index("splashBuild();")
    assert start.count("if (pending) els.status.textContent = pending;") == 2
    do_search = _fn(_APP, "  let doSearch = async (rawQ, opts, silent) => {", "  const doSearchRaw = doSearch;")
    assert do_search.index("splash.statusHold = true;") < do_search.index("startStatusCycle();") < do_search.index("splashStart();")
    restore = _fn(_APP, "  const searchScreenRestore = () => {", "  const cardOpenDuringSearch = () => {")
    assert restore.index("splash.statusHold = true;") < restore.index("startStatusCycle();")
    stop_splash = _fn(_APP, "  const splashStop = (instant) => {", "  const splashCrownWinner = (tr) => {")
    assert stop_splash.index("splashReleaseChip();") < stop_splash.index("splash.statusHome = null;") < stop_splash.index("splashStatusRelease(node);")
    assert "splashStatusRelease(node);" in _fn(_APP, "  const splashYield = () => {", "  const splashStart = () => {")
    adopt = _fn(_APP, "  const splashAdoptStatus = () => {", "  const splashReleaseStatus = () => {")
    assert "splash.statusHome = (cur && cur.msmStatusHome) || { parent: cur, next: st.nextSibling };" in adopt
    assert "splash.node.msmStatusHome = splash.statusHome;" in adopt
    # a direct clear of the chip belongs to the placeholder slot, the return
    # from the leaving splash, and the dock caption for an empty queue
    assert _APP.count("els.status.textContent = '';") == 3
    assert _APP.count("statusClear();") == 5


def test_exits_mirror_entrances_and_yield_to_reduced_motion():
    assert "const EXIT_EASE = 'cubic-bezier(0.3, 0, 0.8, 0.15)';" in _APP
    node_exit = _body(_APP, "  const nodeExit = (node, frames, ms) => {")
    assert "if (node.dataset.exiting || prefersReducedMotion() || typeof node.animate !== 'function') { node.remove(); return; }" in node_exit
    assert "node.classList.add('is-exiting');" in node_exit
    dialog_exit = _body(_APP, "  const dialogExit = (dialog) => {")
    assert "if (prefersReducedMotion()) { dialog.remove(); return; }" in dialog_exit
    assert "{ opacity: '0', transform: 'scale(0.96)' }" in dialog_exit and "duration: 250" in dialog_exit
    share = _fn(_APP, "  const buildShareBtn = (tr, anchor) => {", "  const buildServiceLinks = (tr, opts) => {")
    assert "closeShareBox(true);" in share
    assert "nodeExit(b, [{ opacity: '1', transform: 'translateY(0)' }, { opacity: '0', transform: 'translateY(8px)' }], 200);" in share
    assert "if (b) b.remove();" not in share
    dialog = _body(_APP, "  const confirmDialog = (opts) => {")
    assert "const leaving = els.body.querySelector('.msm-dialog.is-exiting');\n    if (leaving) leaving.remove();" in dialog
    assert "dialogExit(dialog);" in dialog and "dialog.remove();" not in dialog
    for start in ("  const dockDeleteVideo = (videoId) => {", "  const dockEvictQueueRow = (videoId) => {"):
        body = _body(_APP, start)
        assert body.index("const gone = dockQueueRowGone(videoId);") < body.index("dock.items.splice(i, 1);") < body.index("dockQueueRowExit(gone.node, gone.nextVid);"), start
    ghost = _body(_APP, "  const dockQueueRowExit = (gone, nextVid) => {")
    for needle in ("if (!gone || !list || !list.isConnected || prefersReducedMotion()) return;",
                   "ghost.className = 'msm-qrow_ghost is-exiting';",
                   "ghost.removeAttribute('data-v');",
                   "ghost.setAttribute('aria-hidden', 'true');",
                   "if ('inert' in ghost) ghost.inert = true;",
                   "{ duration: 220, easing: EXIT_EASE, fill: 'forwards' }",
                   "anim.onfinish = done;\n      anim.oncancel = done;"):
        assert needle in ghost, needle
    assert ".msm-qrow_ghost {" in _PLAYER
    assert ".is-exiting {\n  pointer-events: none;\n}" in _CSS


def test_toast_rides_above_the_dock_by_transform():
    """The toast above the full dock is lifted by a transform shift, not by
    the bottom property: when the dock folds into mini or unfolds, the toast
    moves smoothly and causes no layout shift."""
    toast = _CSS[_CSS.index(".msm-toast {"):_CSS.index(".msm-toast::after {")]
    assert "--msm-toast-lift: 0px;" in toast
    assert "transform: translate(-50%, calc(var(--msm-toast-lift) + 10px));" in toast
    assert "bottom: 28px;" in toast
    on = _CSS[_CSS.index(".msm-toast.is-on {"):_CSS.index("body.msm-hasq:not(.msm-dock-mini) .msm-toast {")]
    assert "transform: translate(-50%, var(--msm-toast-lift));" in on
    lift = _CSS[_CSS.index("body.msm-hasq:not(.msm-dock-mini) .msm-toast {"):]
    assert lift.startswith("body.msm-hasq:not(.msm-dock-mini) .msm-toast {\n  --msm-toast-lift: calc(124px + env(safe-area-inset-bottom));\n}")
    assert "bottom: calc(152px" not in _CSS


def test_static_versions_bumped_on_every_page():
    for name in PAGES:
        html = (STATIC / name).read_text(encoding="utf-8")
        assert "components.css?v=133" in html, name
        assert "player.css?v=29" in html, name
    assert "app.js?v=154" in (STATIC / "index.html").read_text(encoding="utf-8")
