# Privacy

Music Search Mate works without accounts. The service does not build personal
profiles and does not ask for names, phone numbers, or email addresses. This
page lists everything the service stores.

## Cookies

Two cookies are set on your first visit:

- **msm_sid**: a session key for the current visitor, kept for about 30
  days. Marked HttpOnly (scripts on the page cannot read it) and
  SameSite=Lax. Used for request limits and to connect events of one visit.
- **msm_puid**: a random visitor code used to count unique visitors, kept
  for about 365 days, SameSite=Lax. It is a random identifier, not an
  account. When the browser asks not to be tracked, this cookie is not set.

## Search events

Anonymous events about searches and page actions are stored in a server-side
database. A record includes the normalized query text, technical details such
as query length, language, and result status, and a daily hash of the IP
address. The plain IP address itself is not stored. Records are not linked to
any person.

Reactions «То» and «Не то» (found / not it) are stored in a separate table.
They rate search quality and remove a bad answer from the cache. A reaction
record holds the search id, the video id, the search type, the reaction type,
the position of the answer in a chain of rejections, the time taken to react,
the session key and a daily hash of the IP address.

Events of one visit are tied together by the session cookie and the visitor
code. Search events are kept for 90 days and reactions for 180 days, then
deleted automatically.

## Diagnostics

Every search gets a diagnostic trace in a monitoring service the author runs
on his own server (Langfuse): the query text (up to 400 characters), how the
model read it, the candidate tracks and the timings. Traces exist to debug
search quality and are available only to the author. Server logs are
size-limited and rotate; a log line can hold a short fragment of a query (up
to 80 characters) and the network the request came from.

## Caches

Track facts and lyrics (up to 360 days), share links and preview cards are
cached on the server, so a repeated request is answered without a new
lookup. Caches hold track names and identifiers, not visitor data.

## Third parties

Cover images are loaded by the visitor's browser directly from the CDNs of
YouTube (i.ytimg.com), Apple (mzstatic.com) and Last.fm. These companies see
the visitor's IP address and browser, as with any embedded image. No other
third-party resources are loaded.

## Google Analytics

The site uses Google Analytics 4 (measurement ID G-WJPEXLCS3B). It receives
standard telemetry about a session start, a search (started and finished,
with the query length and language), opening a result, a reaction to an
answer, a share, a service link and a download click. Query texts are not
sent to Google.

## Do Not Track

If the browser asks not to be tracked (Do Not Track or Global Privacy
Control), the page sends no behavioural events for that visit, the server
stores none from such requests, and nothing from them goes to Google
Analytics. The visitor code cookie is not set.

One exception: reactions «То» and «Не то» are delivered anyway, because the
search needs them to learn whether an answer was right and to remove a wrong
one from the cache. Such a reaction carries the search id, the video id, the
search type, its position in a chain of rejections and the time taken to
react. On the server it is stored with the session cookie and a daily hash
of the IP address, without the visitor code. Server-side records of searches
and of tracks opened are kept regardless of this setting.

## Request limits

Daily request limits are counted per session cookie and per a daily hash of
the IP address. The limits protect the service from automated load. Requests
to technical addresses that do not exist on the site (a sign of a scanner)
can place a whole network under tighter limits for up to 30 days.

## Playback

Playback on the site streams the track's audio from the source video
through the service. A visitor can also save a track as a file with tags
and cover art; daily limits apply.

Questions about this page: workwithkonstantin@gmail.com.

- [About](/about)
- [Contact](/contact)
- [Home](/)
