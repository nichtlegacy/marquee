# Architecture

marquee is a single Python process with a CLI, synchronous HTTP clients and a short-lived Chromium renderer. The scheduler calls the same cycle as `marquee run`. The [landing page](site.md) is a separate static site with no connection to the running service.

## Publishing cycle

```mermaid
flowchart TD
  A["Load state and resolve the live week"] --> B["Try to close the previous post"]
  B --> C["Collect metadata and calendars"]
  C --> D["Rank titles and fingerprint the selection"]
  D --> E{"Current post needs a write?"}
  E -->|No| I["Record cycle success"]
  E -->|Yes| F["Fetch artwork and render PNG"]
  F --> G{"Message ID stored?"}
  G -->|Yes| H["PATCH existing message"]
  G -->|No| J["Persist pending marker and POST"]
  H --> I
  J -->|Confirmed| I
  J -->|Uncertain| K["Keep marker for recovery"]
```

The diagram shows scheduled delivery. A failed archive attempt is logged separately so the current week can proceed. A failed current cycle does not advance `last_success`. A deleted current message can move from edit to creation. See [delivery and recovery](discord.md#lifecycle).

1. [CLI](../src/marquee/cli.py) loads [configuration](configuration.md) and checks storage. [Week calculations](../src/marquee/weeks.py) use the configured time zone and Monday rollover.
2. [Collection](../src/marquee/collect.py) builds a `Week` with titles, library statistics and calendar candidates from [HTTP clients](api.md). Clients are scoped to one cycle and closed in a finally block.
3. [Ranking](../src/marquee/rank.py) scores the titles in memory and builds a `Layout` with one optional featured title and ordered rows. [Selection rules](selection.md) describe all calculations.
4. [The coordinator](../src/marquee/app.py) compares a fingerprint before downloading images. A first post requires a featured title or a nonempty library row. Without a webhook, scheduled cycles still plan and record success but skip delivery and drawing.
5. [Image fetching](../src/marquee/images.py) uses up to eight workers for posters and four for calendar stills. [The renderer](../src/marquee/render/__init__.py) builds localized context and inlines artwork into an [autoescaped Jinja template](../src/marquee/render/templates/poster.html.j2). Chromium waits for text fitting and captures the poster element. The browser closes after each render.
6. [Message assembly](../src/marquee/message.py) builds Discord Components V2 with an attachment, optional Plex links and a timestamp. [Webhook transport](../src/marquee/discord.py) handles multipart requests and retries. No Discord gateway connection or bot process is needed.

## Change detection

The fingerprint covers the featured title and summary, visible rows, ratings, library statistics, selected calendar cards and dates, poster settings, locale code, time zone, branding and editable Discord settings. The webhook ID is checked separately. The current time, webhook token, username, avatar and silent flag are excluded.

This is a digest of selected inputs. Replacing local artwork in place or editing a translation without changing the locale code may leave the digest unchanged. A change to a tracked setting can trigger an edit even if the resulting pixels look identical. Archive finalization forces a render and edit. An explicit `run --out` also draws the current week even when delivery would be skipped.

## State and failure boundaries

[State storage](../src/marquee/state.py) writes a temporary file in the same directory, flushes it to disk and atomically replaces `state.json`. This protects a single writer from partial files. There is no coordination between two concurrent publishers. Keep one instance per state directory and stop the scheduler before a manual publishing run.

A new POST has a separate durable checkpoint before the request. If the outcome is unknown, the marker prevents another POST for that week and destination until [recovery](discord.md#recovering-an-unconfirmed-post). The [operations guide](operations.md#state) describes retained records.

## Other entry points

- [Doctor](doctor.md) runs independent probes and a temporary offline render. Its service checks have stricter timeout and redirect rules than normal collection.
- [Demo](../src/marquee/demo.py) supplies fictional metadata and generated artwork to the same ranking and rendering code.
- [Localization](localization.md) supplies UI text and formatting. Plex and TMDb supply media metadata.
