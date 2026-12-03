"""Deleting a track from the queue with a confirmation.

The browser behavior is not checked here. Here are the ties that hold the
joint: the cross opens the dialog, the deletion and its event live in one
place, Escape yields to the dialog, the texts in two languages, a late card
does not bring the deleted track back."""
from pathlib import Path

_SRC = (Path(__file__).resolve().parents[2] / "web" / "static" / "app.js").read_text(encoding="utf-8")


def test_cross_opens_confirmation_and_delete_lives_in_one_place():
    """The row cross calls the dialog and does not delete; the deletion and
    the queue_delete event only inside dockDeleteVideo (by the track id)."""
    cross = _SRC.index("li.querySelector('.msm-qrow__del').addEventListener('click'")
    block = _SRC[cross:cross + 400]
    assert "dockDeleteAsk(tr, e.currentTarget);" in block
    assert "msmTrack('queue_delete'" not in block
    assert "dock.items.splice" not in block
    assert _SRC.count("msmTrack('queue_delete'") == 1
    deletion = _SRC.index("const dockDeleteVideo = (videoId) => {")
    assert "msmTrack('queue_delete', { pos: i });" in _SRC[deletion:deletion + 400]


def test_confirm_texts_in_both_languages():
    assert "confirmQueueText: 'Удалить «{t}» из очереди?'" in _SRC
    assert 'confirmQueueText: \'Remove "{t}" from the queue?\'' in _SRC
    assert "confirmQueueTextAny: 'Удалить трек из очереди?'" in _SRC
    assert "confirmQueueTextAny: 'Remove this track from the queue?'" in _SRC
    # the title is inserted by a function: $& and the like in the title are not commands
    assert "T.confirmQueueText.replace('{t}', () => (title || String(tr.a || '').trim()))" in _SRC
    # cut by code points: no half of an emoji before the ellipsis
    assert "Array.from(dockDisplayTitle(tr))" in _SRC
    assert "textId: 'msm-confirm-queue-text'" in _SRC


def test_queue_escape_yields_to_open_dialog():
    """The Escape listener of the queue panel stands in the capture phase
    before the dialog one: without the yield it would close the panel under
    the dialog."""
    at = _SRC.index("if (els.body.classList.contains('msm-queue-open')) {\n        e.stopImmediatePropagation();")
    assert "if (els.body.querySelector('.msm-dialog')) return;" in _SRC[at - 900:at]
    # a held Escape does not close everything in a row
    assert "if (e.key !== 'Escape' || e.repeat) return;" in _SRC[at - 900:at]


def test_dialog_ignores_scrim_click_right_after_opening():
    """The scrim of the common dialog does not close the window in the
    first 350 ms and on a repeated click of a series (the second click of a
    double click on the button that opened the dialog lands on the scrim)."""
    at = _SRC.index("const openedAt = Date.now();")
    assert "if (Date.now() - openedAt < 350 || e.detail >= 2) {" in _SRC[at:at + 400]


def test_closed_dialog_swallows_the_repeat_click():
    """A repeated click at the same place where the button that closed the
    dialog was does not pass through the window (the second click of a
    double click touches a queue row or the panel scrim under it). A click
    at another place must not be swallowed."""
    at = _SRC.index("const swallowClicks = (ev) => {")
    block = _SRC[at:at + 1200]
    assert "ev.stopPropagation();" in block and "ev.preventDefault();" in block
    assert "Math.abs(ev.clientX - closeClick.x) <= 24" in block
    assert "Date.now() - closeClick.t >= 350" in block
    # guard armed only for pointer clicks that carry coordinates
    assert "if (ev && ev.detail >= 1) {" in _SRC
    # a new dialog disarms the guard of the previous one: otherwise a fast
    # "Delete" in the new window, whose buttons stand at the same place,
    # would be swallowed
    assert "let dialogClickGuard = null;" in _SRC
    guard_open = _SRC.index("if (dialogClickGuard) {")
    assert "document.removeEventListener('click', dialogClickGuard, true);" in _SRC[guard_open:guard_open + 200]


def test_late_card_does_not_revive_deleted_track():
    """A card whose preparation started while the track was in the queue
    does not bring it back after the deletion: all four staleness checks in
    applyResponseCore account for the disappearance of the track from the
    queue."""
    assert _SRC.count("|| goneFromQueue()) return;") == 4
    # the "was in the queue" snapshot is taken at the click on the row: the card
    # is prepared for seconds
    assert "wasInQueue: dock.items.some((x) => x.v === it.v) }" in _SRC
    assert "? opts.wasInQueue : dock.items.some((x) => x.v === tr.videoId);" in _SRC


def test_rows_carry_track_id_for_focus():
    """Focus inside the list is looked up by the track id: the list is
    redrawn as a whole."""
    assert "li.dataset.v = String(tr.v || '');" in _SRC
