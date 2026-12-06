[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE) [![Tests](https://github.com/vonavikon/music-search-mate-web/actions/workflows/tests.yml/badge.svg)](https://github.com/vonavikon/music-search-mate-web/actions/workflows/tests.yml) [![Telegram bot](https://img.shields.io/badge/bot-music--search--mate-0071e3)](https://github.com/vonavikon/music-search-mate-bot) [![VirusTotal](https://img.shields.io/badge/VirusTotal-62%2F62_clean-brightgreen)](https://www.virustotal.com/gui/file/8b5d98197090c2bd10277af38b28f63caf6669d7f11e0e7a76193f11cc770040)

# Music Search Mate Web

[Русский](README.ru.md) · **English** · [Español](README.es.md) · [Français](README.fr.md) · [简体中文](README.zh.md)

A web app that finds a song from a plain-language description: a line of lyrics, a mood, the scene of a movie you heard it in. **Live:** [musicsearchmate.pro](https://musicsearchmate.pro) · **Telegram bot:** [@music_search_mate_bot](https://t.me/music_search_mate_bot)

![Screen recording: a plain-language request becomes search queries, the best candidate is picked, the track card opens with lyrics and plays in the docked player](docs/how-it-works.gif)

*About 45 seconds, no sound, English interface. A request goes through four steps (read, search, choose, fill the card). Then "Nope" takes the next candidate from the same pool, "Yes" puts the track in the queue, and "Find similar" starts a new search from the card. [MP4, full frame rate](docs/how-it-works.mp4).*

> an upbeat song from the morning run scene
> песня из рекламы, где парень бежит за автобусом
> something like Moby - Porcelain

The answer is a track card: title, artist, cover art, a short bio of the artist, a fact about the track, lyrics where they exist. The whole track plays in a player docked at the bottom of the page, and the full tagged file can be downloaded.

## What it is

Music Search Mate is a search engine for recordings. It keeps no catalogue of its own: when you describe a song, it searches public platforms (YouTube first, SoundCloud when YouTube comes up short) and builds the answer from what it finds there. The Telegram bot [music-search-mate](https://github.com/vonavikon/music-search-mate-bot) does the same in a chat. This repository is the web version; the two share the search engine in `services/`.

There is no personal account and no taste profile. A query typed into the search field always starts a fresh search; only the "Nope" chain remembers what you rejected.

## What it does

- **Search by description.** A language model turns your words into search queries; yt-dlp searches YouTube first and SoundCloud when YouTube comes up short; a second model call picks the best candidate.
- **Search by link.** A link to a track on YouTube, SoundCloud, Bandcamp or VK pasted into the search field opens the card directly (VK video links work too; `vk.com/audio` links are refused).
- **Search that asks back.** When a request can be read in more than one way, the site asks a clarifying question instead of guessing.
- **Explore.** "Nope" moves to the next candidate and remembers what you turned down. "Find similar" searches from the track on the card. "Fun fact" shows a fact about the track.
- **Surprise me.** The die button deals one of 38 ready-made requests (a genre, an instrument, a scene, a region, a source or a "sounds like") together with a track that was checked to exist and to play.
- **Player and queue.** Every track you mark with "Yes" joins the queue and plays in the docked player, one after another. Where lyrics have timings, the current line follows the playback.
- **Share.** A card opens by link, `/t/<videoId>`, with a preview image in messengers.
- **Downloads.** Audio as an `.m4a` file with artist, title, album tags and cover art. 30 downloads a day per visitor by default.
- **Two languages.** Russian and English, switch in the page header.

## How the search works

One request goes through four steps.

1. **Reading the request.** A language model turns your words into a search plan: the kind of request (a specific track, a mood, a song from a film, a game or an ad, or "similar to this one"), the artist and track it refers to, and several search queries phrased the way people title their uploads. A line of lyrics goes in as a quote. A link skips this step.
2. **Searching.** yt-dlp runs the queries on YouTube and returns the top results for each. Three queries run at a time; the engine stops when the pool holds enough distinct tracks (about 48). If YouTube yields too few, SoundCloud is queried as well.
3. **Choosing.** A second model call compares the candidates with the request (titles, channels, durations, view counts), picks one and explains the choice in a line. When the candidates are equally plausible or the confidence is low, the site asks back. When several versions are legitimate (original, live, remaster), it offers a list.
4. **Filling the card.** The track gets its cover, album and length. The artist bio and similar artists come from Last.fm. Lyrics come from LRCLIB when it has them. "Fun fact" is fetched on request by a web-search model. Audio is fetched from the source with yt-dlp (ffmpeg remuxes it into `.m4a` when needed), and a tagged `.m4a` is built for a download.

What comes after the first answer:

- "Nope" takes the next candidate from the same pool, and the tracks you rejected do not come back.
- "Find similar" starts a new search from the track on the card.
- "Yes" puts the track in the queue.
- A query typed into the search field starts a fresh search: the context of the previous request is not carried over.

Without an LLM key the first and the third steps are skipped: the site runs the plain search and shows the raw list of candidates, marked as a fallback.

Repeated requests are cheap: search results, metadata and lyrics are cached, and the cache can be shared with a bot instance.

## How it works (code layout)

```
browser
  │  GET /api/search/stream (SSE)
  ▼
FastAPI  web/app.py        routes, limits, sessions, anti-abuse
  │      web/pipeline.py   the card: metadata, the refine pool
  ▼
engine   services/         shared with the Telegram bot
         LLM turns the description into queries, yt-dlp searches,
         Last.fm adds bios and similar artists, a second LLM call ranks
  │
  │  card, candidates and progress as SSE events
  │  audio: GET /api/stream/<id> (yt-dlp, ffmpeg)   download: GET /api/download/<id>
  ▼
front end  web/static/     plain JavaScript, no build step
```

The rest of `web/` is supporting modules: caches for search results, resolved links and metadata, the proof-of-work and honeypot, the event store, share-card images. The front end is a few plain scripts without a build step: `app.js` holds the search screen, the smaller ones serve the theme, the sounds, the background and the info pages.

## Operations

- **Abuse protection.** Hourly limits per address and per session, a proof-of-work challenge for flagged visitors, and process-wide hourly ceilings; every limit is an environment variable.
- **Observability.** Local SQLite analytics with salted identifiers (search events are kept for 90 days, "Yes" and "Nope" reactions for 180 days), optional Google Analytics 4 and Langfuse tracing, Prometheus metrics for the operator (localhost by default).

## Running from source

You need Python 3.12+, ffmpeg and [deno](https://deno.com) on PATH. deno is the JavaScript runtime yt-dlp uses to solve YouTube's n-challenge.

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r web/requirements.txt
cp web.env.example .env      # the app reads .env from the project root
python -m uvicorn web.app:create_app --factory --port 8780
```

Open <http://127.0.0.1:8780>.

### With Docker

```bash
cp web.env.example web.env
mkdir -p data temp && chown -R 10001:10001 data temp   # the container runs as uid 10001
docker compose up -d --build
```

`chown` needs `sudo` on most systems.

For a public domain put your own HTTPS proxy in front (see the notes in `docker-compose.yml`).

### Keys

All of them are optional, and the site starts without any: without an LLM key it falls back to a plain search.

- `BOTHUB_API_KEY`: key for an OpenAI-compatible LLM gateway. The gateway is `BOTHUB_BASE` (default `https://openai.bothub.chat/v1`), the models are `LLM_MODEL` for search and `LLM_MODEL_SONAR` for facts.
- `LASTFM_API_KEY`: artist bios, similar artists and the "Find similar" search. Without it the card shows what the search found and nothing more.
- `LANGFUSE_HOST`, `WEB_LANGFUSE_PUBLIC_KEY`, `WEB_LANGFUSE_SECRET_KEY`: optional tracing.
- `WEB_GA4_MEASUREMENT_ID`, `WEB_GA4_API_SECRET`: optional Google Analytics 4.
- `MSM_CACHE_TOKEN`: optional shared metadata cache with a bot instance (`services/cache_api.py`). Its address is `MSM_CACHE_URL`, `http://127.0.0.1:8090` by default.

Every limit is an environment variable as well: searches per hour (`WEB_RATE_LIMIT_PER_HOUR`, default 3), downloads per day (`WEB_DOWNLOAD_DAILY_LIMIT`, 30), the daily fact limit, stream and lyrics limits, the size of the audio pool (`WEB_AUDIO_POOL_MB`, 500). The process-wide ceilings are variables too: searches, link resolves, lyrics, audio preps and fact context lookups per rolling hour (`WEB_SEARCH_GLOBAL_PER_HOUR`, `WEB_RESOLVE_GLOBAL_PER_HOUR`, `WEB_LYRICS_GLOBAL_PER_HOUR`, `WEB_STREAM_PREP_GLOBAL_PER_HOUR`, `WEB_FACT_CONTEXT_GLOBAL_PER_HOUR`), sonar calls per day (`WEB_FACT_GLOBAL_DAILY_LIMIT`) and LLM searches per day across all visitors (`GLOBAL_DAILY_SEARCH_BUDGET`, default 1000); 0 switches a ceiling off. `/metrics` (Prometheus metrics for the operator) answers only to the addresses in `WEB_METRICS_ALLOW` (localhost by default); in Docker, add the gateway of the container network to that list.

## Tests

The site's tests live in `tests/` and run offline: external services are mocked and the suite refuses any real network connection, so no keys are needed.

```bash
pip install -r requirements.txt -r web/requirements.txt -r requirements-dev.txt
python -m pytest tests/ -q
```

## Limitations

Search quality depends on how well the LLM understands you. yt-dlp lives on YouTube internals, so when YouTube changes something, playback and downloads can break until a new build fixes it.

The service is a search tool, not a music library, and it publishes nothing of its own: audio comes from the source platforms, and the rights stay with the authors. To play and to download, the server keeps temporary copies. After a search it fetches the found track in advance and keeps the file for 30 minutes by default, in case the visitor plays or downloads it. The most played tracks stay longer in a bounded pool (500 MB by default) so that a repeat play starts at once. Everything else on disk is caches: search results, metadata, lyrics and share images. Cover art shown during a search is a pre-built cache (`web/static/artcache/`) kept out of the repository; without it the animation is skipped. A self-hosted instance can be given the cookies of a YouTube account to avoid bot checks: `YTDLP_COOKIEFILE` is a path to the cookie file, and in Docker the file must sit under the mounted `data/` or `temp/`. YouTube may block that account for it.

There is no supported public API: the HTTP endpoints serve the site's own front end.

## Mirror and bug reports

This repository is a read-only mirror: it is regenerated from the private source on every release, so a pull request cannot be merged as is (the maintainer reads every one and ports what fits). Bug reports are welcome in [Issues](https://github.com/vonavikon/music-search-mate-web/issues). For a wrong track, add your query, the track you got and the one you meant. Security problems: please write privately through the [contact page](https://musicsearchmate.pro/contact) instead of a public issue.

## License

Stroke icons come from [Feather](https://feathericons.com) (MIT), brand marks from [Simple Icons](https://simpleicons.org) (CC0); see `THIRD_PARTY_LICENSES.md`.

MIT. The project is not affiliated with YouTube, SoundCloud, Bandcamp, VK, Last.fm, LRCLIB, MusicBrainz, Telegram, GitHub or LinkedIn.
