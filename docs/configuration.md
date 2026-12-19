# Configuration

marquee reads one UTF-8 YAML mapping. The default path is `/config/config.yml`. Use `MARQUEE_CONFIG` or pass `-c PATH` before the command to override it. The CLI flag takes precedence. [Compose setup](operations.md#docker-compose) creates the [annotated example](../config.example.yml) with `marquee init`.

## Minimal English configuration

This example uses one library and leaves publishing disabled. Set the three required variables or their file equivalents, ensure `/data` is writable and replace `Movies` with the exact title or quoted section key from `marquee libraries`.

```yaml
locale: en
timezone: Europe/Berlin
state_dir: /data
plex:
  url: ${PLEX_URL}
  token: ${PLEX_TOKEN}
tmdb:
  read_token: ${TMDB_READ_TOKEN}
libraries:
  - plex: Movies
    label: Movies
```

To enable publishing, add a top-level `discord` block with `webhook_url: ${DISCORD_WEBHOOK_URL}`. Run [doctor](doctor.md) and [preview the poster](operations.md#docker-compose) before starting the scheduler.

## Environment references

Any string in the YAML can reference the environment:

```yaml
token: ${PLEX_TOKEN}            # required: marquee refuses to start if it is unset
url: ${SEERR_URL:-}             # optional: empty when unset
name: ${MARQUEE_BRAND:-PLEX}    # with a default
```

YAML is parsed before string values are expanded. Quote references inside inline mappings. Defaults apply to missing variables. A defined empty string stays empty. Expansion happens before optional blocks are disabled, so use `${NAME:-}` for optional credentials.

Each referenced variable can come from a file instead. For example, set `PLEX_TOKEN_FILE=/run/secrets/plex_token`. Files are read as UTF-8 with surrounding whitespace stripped. Setting both forms is an error. The CLI settings `MARQUEE_CONFIG` and `LOG_LEVEL` are read directly from the environment.

| Variables in the shipped example | Purpose |
|---|---|
| `PLEX_URL`, `PLEX_TOKEN`, `TMDB_READ_TOKEN` | Required for live collection |
| `RADARR_URL`, `RADARR_API_KEY`, `SONARR_URL`, `SONARR_API_KEY` | Optional history and calendars |
| `SEERR_URL`, `SEERR_API_KEY` | Optional request counts |
| `DISCORD_WEBHOOK_URL` | Enables delivery |
| `MARQUEE_BRAND`, `MARQUEE_USERNAME`, `MARQUEE_AVATAR_URL` | Poster branding and webhook identity |
| `MARQUEE_AUTHOR`, `MARQUEE_LOGO_URL`, `MARQUEE_PLEX_EMOJI` | Message author, thumbnail and Plex icon |

Only variables referenced in the YAML affect those fields. Pass them into the container explicitly. `TZ` sets the container time zone. The YAML `timezone` controls week boundaries.

An empty URL disables Seerr, Discord or the corresponding Arr entry. References to an Arr entry disabled this way are cleared. Referencing an undefined Arr name is an error. Active service base URLs must use HTTP or HTTPS with a host and no query or fragment. Use the service root without an API suffix.

Unknown fields in active models and missing required references are configuration errors. One-shot commands that load the file exit with code 2. See [reload behavior](operations.md#first-start-and-config-changes) for the scheduler.

## Top level

| Key | Default | Meaning |
|---|---|---|
| `locale` | `de` | Language of the poster and the message: `de`, `en`, or any file in `locale_dir`. See [localization.md](localization.md) |
| `locale_dir` | none | Directory with extra or overriding locale files (`<code>.yml`) |
| `timezone` | `Europe/Berlin` | Weeks run Monday 00:00 to Sunday 24:00 in this zone |
| `state_dir` | `/data` | Writable directory for `state.json` |

## `branding`

| Key | Default | Meaning |
|---|---|---|
| `name` | `PLEX` | Poster brand, default Discord author and value for `{brand}` in a custom headline |
| `accent` | `#e5a00d` | Colour of the `+N` numbers, event badges and the edge of the Discord card, `#rrggbb` |

## `plex`

| Key | Default | Meaning |
|---|---|---|
| `url` | required | As reachable from the container, e.g. `http://plex:32400` |
| `token` | required | Sent in the `X-Plex-Token` header. See [credential handling](security.md) |
| `timeout` | `30` | Positive, finite timeout in seconds per HTTP operation |

Use a token with read access to the selected libraries. A managed user can limit the libraries visible to marquee.

## `tmdb`

| Key | Default | Meaning |
|---|---|---|
| `read_token` | required | TMDb v4 "API Read Access Token" (Settings → API on themoviedb.org) |
| `language` | from `locale` (`de-DE`, `en-US`) | Language for calendar titles, genres and fallback descriptions. Library titles come from Plex |
| `image_languages` | from `language` (`[de, en]`, `[en]`) | Preferred languages for posters and title logos. Backdrops are text-free when TMDb has one |

TMDb provides vote counts and popularity for ranking, the backdrop and title logo for the large spot, and the "next week" stills.

## `arr` (optional)

A map of named Radarr/Sonarr instances:

```yaml
arr:
  radarr: { type: radarr, url: http://radarr:7878, api_key: "${RADARR_API_KEY}" }
```

Each entry requires `type` (`radarr` or `sonarr`), `url` and a nonempty `api_key` when enabled. Use its name in `libraries[].arr` for [upgrade checks](selection.md#upgrades) and the calendar. See [API permissions and requests](api.md#radarr-and-sonarr).

## `seerr` (optional)

`url` and `api_key` of Seerr, Overseerr or Jellyseerr. marquee reads `/api/v1/request` and counts distinct requesters per title for the bonus on the large spot.

## `libraries`

One entry per row, top to bottom:

| Key | Default | Meaning |
|---|---|---|
| `plex` | required | Library title as shown in Plex, or its section key. `marquee libraries` lists both |
| `label` | required | Poster row heading. Use distinct labels so counts match the right row |
| `arr` | none | Name under `arr:` that manages this library |
| `hero` | `true` | May a title from this library take the large spot? Set `false` to keep this row out of featured selection |
| `emoji` | none | On the Discord button of the large spot when its title comes from this library: a unicode emoji or a custom one as `<:name:id>` |

Choose one to five movie or show libraries. At least one must allow featured titles. Quote numeric keys, for example `plex: "4"`. A name that does not match fails with the list of available libraries. How rows and "next week" share the space: [layout.md](layout.md).

## `filters`

| Key | Default | Meaning |
|---|---|---|
| `min_rating` | `6.0` | Minimum quality (IMDb, else vote-weighted TMDb) |
| `min_votes_movie` | `50` | Minimum TMDb votes for a movie |
| `min_votes_show` | `10` | Minimum TMDb votes for a show |
| `hide_upgrades` | `true` | Drop titles that were only replaced by a better file (needs `arr`) |
| `fill_rows` | `true` | Fill short rows step by step with looser rules |
| `fill_with_new_episodes` | `true` | Then with shows that only got new episodes |
| `episode_max_age_days` | `14` | Maximum days since airing on the evaluation date for returning shows. See [selection](selection.md) |

## `hero`

| Key | Default | Meaning |
|---|---|---|
| `max_same_library_in_row` | `2` | After this many weeks of the same library on the left, the next week must pick another one (if it has a candidate). `0` turns rotation off |
| `seerr_bonus` | `true` | Requested titles score ×1.25, ×1.40 with two or more requesters |

## `posters`

| Key | Default | Meaning |
|---|---|---|
| `source` | `tmdb` | `tmdb`: clean TMDb posters in `image_languages`. `plex`: the library's own posters, including any overlays. `assets`: a local folder first |
| `asset_dir` | none | Required for `assets`. Mount it read-only into the container |
| `asset_patterns` | see below | Tried in order. Placeholders: `{asset_dir}`, `{kind_plural}` (`movies`/`shows`), `{tmdb}`, `{tvdb}`, `{library}`, `{title}`, `{year}` |

The default patterns match a Posterizarr/Kometa asset folder:

```yaml
asset_patterns:
  - "{asset_dir}/.central/{kind_plural}/tmdbid-{tmdb}/poster.jpg"
  - "{asset_dir}/{library}/{title} ({year})/poster.jpg"
```

With `assets`, missing files fall back to TMDb and then Plex. With `tmdb`, Plex is the fallback. With `plex`, marquee only tries the Plex thumbnail. If no image is available, the card displays the title. See [asset path safety](security.md#limit-filesystem-and-network-access).

## `display`

| Key | Default | Meaning |
|---|---|---|
| `posters_per_row` | `6` | 3–8 |
| `poster_ratings` | `false` | Movie audience score from Rotten Tomatoes if available, otherwise IMDb. Shows use IMDb. No badge without a matching score |
| `row_counts` | `false` | Number of new titles next to each row heading |
| `library_totals` | `true` | Bottom left: library sizes with `+N` this week |
| `next_week` | `true` | "Next week" cards (needs a Sonarr or Radarr) |
| `next_week_cards` | `4` | Cards per row, 2–6 |
| `next_week_rows` | `auto` | `auto`: one to three rows based on visible library rows (1 library → 3, 2 → 2, 3+ → 1), or a fixed `1`–`3`. See [layout.md](layout.md) |
| `hero_ratings` | all four | Which ratings the large spot shows, in order: `rt_critic`, `rt_audience`, `imdb`, `tmdb`. They always stay on one line. The last ones are dropped if they do not fit |
| `summary_lines` | `3` | Description lines (1–6), cut at a word with `…` |

Check the [Rotten Tomatoes licensing terms](https://www.rottentomatoes.com/help_desk/licensing) before sharing scores. A static PNG cannot link each score to its movie page. To omit these scores, set `hero_ratings: [imdb, tmdb]` and keep `poster_ratings: false`.

## `discord` (optional)

| Key | Default | Meaning |
|---|---|---|
| `webhook_url` | none | Empty disables publishing. Use `render` for a file. Webhook query parameters are stripped |
| `username`, `avatar_url` | webhook's own | Override name and picture on initial POST only |
| `author` | `branding.name` | Small line above the headline |
| `author_emoji` | none | Emoji before the author, unicode or `<:name:id>` |
| `logo_url` | none | Square image top right of the message, e.g. your server logo |
| `headline` | from `locale` (`New on Plex` in English) | Message headline supporting `{brand}` and `{week}` |
| `plex_button` | `true` | Link buttons "Open in Plex" and one for the title in the large spot. The headline links to Plex too |
| `plex_web_url` | `https://app.plex.tv/desktop` | Plex Web base URL for links. Use a URL reachable by channel members |
| `plex_emoji` | none | Unicode or custom emoji `<:name:id>` on the Plex button and in the footer |
| `silent` | `true` | Post without push notifications |

Custom emoji IDs must contain 15–25 digits. For example, use `"<:Plex:123456789012345678>"`. To find the real ID, type `\:Plex:` in a Discord message box and send it; Discord shows `<:Plex:1234…>`, which is the value to use. A channel webhook can show emoji from its own server. Whether emoji from other servers work depends on the channel's *Use External Emojis* permission for @everyone.

Details: [discord.md](discord.md).

## `schedule`

| Key | Default | Meaning |
|---|---|---|
| `update_every_minutes` | `60` | Minutes between cycle starts, minimum 5. Unchanged live messages skip rendering |
| `rollover_hour` | `3` | Local Monday hour (0–23) when the previous week closes. A new post waits for visible content |
