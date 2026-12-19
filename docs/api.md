# API integrations

marquee provides a [command-line interface](operations.md#commands). It has no inbound HTTP API, webhook receiver or web dashboard. The landing page uses local demo files. This reference describes the outbound requests made by the application.

## Preview a Discord payload

From a configured Compose checkout with a webhook set, run the following command. It reads live sources and writes files without contacting Discord or updating state.

```bash
docker compose run --rm marquee render --out /data/preview.png --message /data/card.json
```

The PNG and JSON appear under `./data/`. The JSON is the array of Components V2 objects. A typical first object has `type: 17`, an integer `accent_color` and nested components. Its gallery refers to the upload name for the week, such as `attachment://marquee-2026-w50.png`. The output filename on disk can differ. The [Discord transport](discord.md#requests) adds attachment metadata, flags and mention controls when publishing.

## Plex

The [Plex client](../src/marquee/sources/plex.py) sends `X-Plex-Token` and requests JSON at the configured base URL. Metadata responses use the `MediaContainer` envelope.

| GET path | Parameters and result |
|---|---|
| `/` | Server identity, including `machineIdentifier` for Plex links |
| `/library/sections` | Read `Directory` and match the configured title or key |
| `/library/sections/{key}/all` | For totals, use type 1 (movie) or 2 (show) and a zero-size container. Read `totalSize` or `size` |
| `/library/sections/{key}/all` | For additions, use type 1 (movie) or 4 (episode), with `addedAt>>` and `addedAt<<` as Unix seconds. Group episodes by `grandparentRatingKey` |
| `/library/metadata/{ratingKey}` | `includeGuids=1` returns the parent show or movie, ratings and external identifiers |
| `/photo/:/transcode` | Plex artwork path in `url`, with width, height, minimum size and upscaling |

A failed library or metadata lookup can stop the cycle. A failed identity lookup during publishing can leave the card without Plex links. The additions query reads a single response per section.

## TMDb

The [TMDb client](../src/marquee/sources/tmdb.py) uses a v4 API read token as `Authorization: Bearer …` against `https://api.themoviedb.org/3`. Media is `movie` or `tv`.

| GET path | Use |
|---|---|
| `/configuration` | Check authentication |
| `/{media}/{id}` | Request `language`, read votes, popularity, localized genres, release dates and fallback descriptions |
| `/{media}/{id}/images` | Request `include_image_language` with the preferred languages plus `null` for text-free images |
| `https://image.tmdb.org/t/p/{size}/{path}` | Separate client without the bearer token. Sizes are w342 for posters, w500 for logos, w780 for calendar images and w1280 for backdrops |

The client caches detail and image-list responses for its lifetime, normally one cycle. A handled source error returns empty metadata. Missing votes can affect eligibility. See [artwork fallbacks](selection.md#artwork-of-the-large-spot).

## Radarr and Sonarr

The [Arr client](../src/marquee/sources/arr.py) appends `/api/v3` to each base URL and sends `X-Api-Key`. Configure the service root, including any reverse proxy prefix, without the API suffix.

| GET path | Inputs and purpose |
|---|---|
| `/system/status` | Read the version during checks |
| `/movie`, `/series` | Resolve a Radarr `tmdbId` or Sonarr `tvdbId` to the first matching internal ID |
| `/history/movie`, `/history/series` | Filter by `movieId` or `seriesId` and `eventType=3` for prior imports |
| `/history/series` | With `eventType=5` and `includeEpisode=true`, identify episodes replaced for reason `Upgrade` |
| `/calendar` | ISO dates `start` and `end` for the following week, `unmonitored=false`, plus `includeSeries=true` on Sonarr |

A handled history error leaves the title unfiltered. A failed calendar contributes no entries from that instance. Calendar selection is [scored separately](selection.md#next-week).

## Seerr, Overseerr and Jellyseerr

The [Seerr client](../src/marquee/sources/seerr.py) uses `X-Api-Key` under `/api/v1`. The `check` command reads `GET /status`. The doctor probe reads `GET /request?take=1`.

With the request bonus enabled, `GET /request` uses `take=100`, increasing `skip` by 100, `sort=added` and `filter=all`. Collection stops after a short page or 5,000 requests. Distinct requester IDs are counted per media type and TMDb ID. A handled request error discards the partial counts for that cycle.

## Timeouts and retries

[Source JSON requests](../src/marquee/sources/http.py) use up to three attempts for transport errors and HTTP 429, 500, 502, 503 or 504. The default timeout is 30 seconds per HTTP operation. Plex uses `plex.timeout`. Retryable HTTP responses use a numeric `Retry-After` or a delay of two seconds times the attempt number, capped at 30 seconds. Image downloads use a single attempt. Invalid response formats can still fail a cycle.

[Doctor](doctor.md#service-checks) uses independent probes. [Discord](discord.md#errors) has separate rules because retrying a post after a lost response could duplicate it.
