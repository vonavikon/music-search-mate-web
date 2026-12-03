"""Validation of the local /artcache cover cache (scripts/build_art_cache.py).

The cache is an artifact of a local build (it is not kept in git and
travels to the server as a separate step), so without the cache the tests
are skipped silently: a CI on a clean checkout does not see them. After a
manual run of the build (``python3 scripts/build_art_cache.py``) the run is
obligatory: the manifest, the files and the album metadata (year in every
entry) are checked against the disk.
"""
import json
from pathlib import Path

import pytest

ARTCACHE = Path(__file__).resolve().parents[2] / "web" / "static" / "artcache"
MANIFEST = ARTCACHE / "manifest.json"

# Build parameters (keep in sync with scripts/build_art_cache.py):
# quality up to 1200x1200bb, the artist pool 941, the set 894 -> 2001.
MANIFEST_MIN_ITEMS = 2000
FILE_LIMIT = 250 * 1024   # each cover file is strictly less than 250KB
TOTAL_LIMIT = 300 * 1024 * 1024  # the total size of the cache is less than 300MB
SMALL_FILE = 15 * 1024    # 200x200 fallbacks must not remain

# Entries without a year: the album is delisted from iTunes (the source of
# the year), the cover is valid. If the pair shows up in the store again,
# the build adds the year itself and the entry can be removed from here.
DELISTED_NO_YEAR = {
    ("Sofiya Rotaru", "Я же его любила - Single"),
    ("Sofiya Rotaru", "Одна калина - Single"),
}

pytestmark = pytest.mark.skipif(
    not MANIFEST.exists(), reason="локальный artcache не собран (scripts/build_art_cache.py)"
)


def _entries() -> list[dict]:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def test_manifest_is_valid_json_list():
    entries = _entries()
    assert isinstance(entries, list) and entries


def test_manifest_grew_by_target():
    """Checks: the manifest holds at least the target number of entries (2000)."""
    assert len(_entries()) >= MANIFEST_MIN_ITEMS


def test_every_entry_has_album_metadata():
    """Album data for the deck: artist/album are not empty, year is an int.

    The front end reads the full keys file/artist/album/genre
    (web/static/app.js). The exception is DELISTED_NO_YEAR: the album is
    delisted from iTunes, the source has no year.
    """
    for entry in _entries():
        assert isinstance(entry.get("file"), str) and entry["file"].endswith(".jpg")
        assert str(entry.get("artist", "")).strip(), entry
        assert str(entry.get("album", "")).strip(), entry
        assert "genre" in entry, entry
        if (entry.get("artist"), entry.get("album")) in DELISTED_NO_YEAR:
            continue
        year = entry.get("year")
        assert isinstance(year, int) and 1000 < year < 3000, entry


def test_every_file_exists_jpeg_and_within_limits():
    entries = _entries()
    total = 0
    for entry in entries:
        path = ARTCACHE / entry["file"]
        assert path.is_file(), entry["file"]
        data = path.read_bytes()
        assert data[:3] == b"\xff\xd8\xff", entry["file"]  # the JPEG magic
        assert len(data) < FILE_LIMIT, entry["file"]
        assert len(data) >= SMALL_FILE, entry["file"]  # no 200x200 fallbacks
        total += len(data)
    assert total < TOTAL_LIMIT


def test_files_unique_and_no_orphans():
    """The manifest covers all the jpg files of the cache one-to-one
    (numbering from 000.jpg)."""
    entries = _entries()
    files = [entry["file"] for entry in entries]
    assert len(files) == len(set(files))
    on_disk = {p.name for p in ARTCACHE.glob("*.jpg")}
    assert set(files) == on_disk
