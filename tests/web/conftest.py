"""Shared fixtures of the web tests.

WEB_DATA_DIR moves the analytics SQLite files (web-events.db and
web-events.salt) into tmp_path of each test, so tests never write to the
data/ directory of the repository. The autouse fixture is function-scoped
and runs before the application is created.
"""
import pytest


@pytest.fixture(autouse=True)
def _web_data_dir(monkeypatch, tmp_path):
    web_data = tmp_path / "web-data"
    monkeypatch.setenv("WEB_DATA_DIR", str(web_data))
    # The engine database: the site lifespan calls services.store.init_db(),
    # which opens services.store.DB_PATH (the name was imported from config at
    # module load, WEB_DATA_DIR does not affect it). Move it to tmp. The
    # directory is created here because init_db() runs in the lifespan before
    # the other databases and does not create it itself.
    web_data.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("services.store.DB_PATH", str(web_data / "music-search.db"))
    # Test HTTP setup: Secure cookies are off here, since TestClient does not
    # keep Secure cookies over http and would break session chains; test_netsec
    # checks the default behavior through delenv.
    monkeypatch.setenv("WEB_COOKIE_SECURE", "0")


@pytest.fixture(autouse=True)
def _fresh_feedback_counters():
    """Nope votes on cache entries and per-address counters are module-level:
    reset before each test, or the test client address runs out of its limit
    within the whole run."""
    from web import feedback as web_feedback
    web_feedback._reset_votes()
    yield


@pytest.fixture(autouse=True)
def _no_real_subprocess(monkeypatch):
    """Real subprocesses are forbidden: the fast path of web/media.py (_run_cmd)
    runs a live yt-dlp/ffmpeg. Tests in this folder mock the engine layer
    (MediaService.download_audio), not subprocesses, so web.media._run_cmd is
    replaced by a refusal (rc=1): prepare goes straight to the engine fallback,
    which each test mocks itself. Fast-path tests override _run_cmd on top of
    this one (monkeypatch is LIFO)."""
    async def _refuse(args, timeout):
        return 1, b"real subprocess disabled in web tests"

    monkeypatch.setattr("web.media._run_cmd", _refuse)
    # Server-side audio prewarm is off by default: otherwise SSE tests with an
    # ok response would call media.prepare and reach the engine network. The
    # prewarm test enables the flag and mocks prepare itself.
    monkeypatch.setenv("WEB_AUDIO_PREWARM", "0")


@pytest.fixture(autouse=True)
def _no_musicbrainz(monkeypatch):
    """MusicBrainz release search (album label) is silent by default: tests/web
    run offline, as with the other sources (Last.fm and the LLM are mocked by
    the tests themselves). Silent means no album_label / album_tracks_total
    fields; tests mock web.pipeline._mb_release_info on top (monkeypatch is
    LIFO)."""
    async def _silent(artist, album):
        return None, None

    from web import pipeline as _web_pipeline
    monkeypatch.setattr(_web_pipeline, "_mb_release_info", _silent)


@pytest.fixture(autouse=True)
def _no_langfuse_export(monkeypatch):
    """Langfuse keys from the developer environment or .env must not start the
    exporter in tests: WebPipeline.search/resolve calls tracing.init, and the
    OTEL exporter would keep hitting a dead local langfuse (127.0.0.1:3100)
    and pollute the test output. LANGFUSE_* and WEB_LANGFUSE_* are removed and
    pinned to an empty string: delenv alone is not enough, because
    _build_config() calls load_dotenv(), which would bring the keys back from
    .env (it does not override variables that are already set). An empty value
    disables tracing (the LASTFM_API_KEY pattern); the production path is
    unchanged."""
    for name in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY",
                 "LANGFUSE_HOST", "LANGFUSE_BASE_URL",
                 "LANGFUSE_ENVIRONMENT",
                 "WEB_LANGFUSE_PUBLIC_KEY", "WEB_LANGFUSE_SECRET_KEY"):
        monkeypatch.delenv(name, raising=False)
        monkeypatch.setenv(name, "")


@pytest.fixture
def quiet_card_meta(monkeypatch):
    """The card metadata cascade is silent: MetadataService.resolve -> None.
    Without a Last.fm key the cascade still calls iTunes for the cover, so
    every test with a search winner (candidates + best_index) would reach it
    for real. The pipeline, the search cache and the card run their real code
    with the "cascade did not answer" fallbacks (channel, ytimg). Request it
    explicitly, through the engine fixture or in the test itself; tests of the
    cascade (test_meta_cache.py, test_album_tracks.py and neighbors) replace it
    more precisely with their own fixtures."""
    async def silent(self, info, video_id):
        return None

    monkeypatch.setattr("services.metadata.MetadataService.resolve", silent)
