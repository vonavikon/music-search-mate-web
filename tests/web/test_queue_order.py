"""The «То» verdict (RU: "That's the one") moves a track to the front of
the queue; search inside the queue.

Behaviour in a browser is not checked here. Checked are the three ties that
hold the seam: the markup of the field, the order of actions in the «То»
handler, and the allowed event names."""
from pathlib import Path

import web.analytics as web_analytics

_ROOT = Path(__file__).resolve().parents[2]
_HTML = (_ROOT / "web" / "static" / "index.html").read_text(encoding="utf-8")
_SRC = (_ROOT / "web" / "static" / "app.js").read_text(encoding="utf-8")


def test_queue_find_markup():
    """The search field sits in the queue panel between the heading and the
    list and stays hidden while the queue holds fewer than two tracks; the
    placeholder exists in two languages."""
    head = _HTML.index('class="msm-queue__head"')
    find = _HTML.index('class="msm-queue__find is-hidden" id="queueFind"')
    listing = _HTML.index('class="msm-queue__list" id="queueList"')
    assert head < find < listing
    assert 'id="queueSearch" type="search"' in _HTML
    assert 'maxlength="80"' in _HTML[find:listing]
    assert 'id="queueSearchClear"' in _HTML
    assert "queueFindPlaceholder: 'Поиск по очереди'" in _SRC
    assert "queueFindPlaceholder: 'Search queue'" in _SRC


def test_like_promotes_track_before_history_push():
    """In the «То» handler the track first moves to the front of the queue and
    only then goes into the history. historyPush does not read the queue, so
    this is a fixed order of two steps, not a technical dependency."""
    hit = _SRC.index("msmTrackEssential('verdict_hit'")
    promote = _SRC.index("dockPromoteVideo(tr.videoId, tr);", hit)
    push = _SRC.index("historyPush(tr);", hit)
    assert hit < promote < push < hit + 1500


def test_queue_filter_resets_when_one_track_left():
    """The filter resets when one track is left in the queue: the search
    field is hidden then, and a row hidden by the filter would have no way
    to show up again."""
    render = _SRC.index("const dockRenderQueue = () => {")
    assert "if (dockQueueFilter && dock.items.length < 2) {" in _SRC[render:render + 1500]


def test_queue_events_reach_storage():
    """Both names are in the allowed list of the server: without that
    /api/events drops them silently."""
    assert {"queue_promote", "queue_filter"} <= web_analytics.EVENT_NAMES
    assert "'queue_promote'" in _SRC and "'queue_filter'" in _SRC
