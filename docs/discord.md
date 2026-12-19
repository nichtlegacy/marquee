# Discord

marquee posts through a channel webhook. No bot, no gateway connection, no permissions beyond the one channel.

## Setup

1. In Discord: *Server Settings → Integrations → Webhooks → New Webhook*, pick the channel, *Copy Webhook URL*.
2. Store it as the secret `secrets/discord_webhook_url` (Compose) or in the *Discord webhook URL* field (Unraid template). You can also pass `DISCORD_WEBHOOK_URL` directly.
3. `marquee check` confirms the webhook with a `GET`, which posts nothing.

Treat the URL like a password. Anyone with it can post into the channel. Query parameters are stripped, so a thread ID in the query will not select a thread. Use a channel webhook that works without extra parameters. See [security and rotation](security.md).

A read-only channel works well: members can read and react, only the webhook posts.

## Lifecycle

```
Monday 03:00   week 51 starts             nothing posted yet (empty week)
Monday 11:00   first movie added           POST  → message for week 51
hourly         content changed?            PATCH → same message, new image
hourly         nothing changed             no Discord request
next Monday    03:00 rollover              PATCH week 51 one last time (final), then week 52 starts
```

A week starts with the first visible highlight or poster. Detected upgrades and calendar cards alone do not trigger a message. The current week's message updates in place. Earlier weeks stay as an archive.

Closing the previous card is best effort. If an edit fails, marquee logs a warning, processes the current week and retries the archive on later runs during the following week. A deleted archive is never reposted.

Each week stores the webhook ID alongside the message ID. Rotating the token for the same webhook preserves the connection. Switching to a different webhook starts a new card for the current week and leaves earlier cards where they are. Use a separate state directory for each channel if you run multiple instances. Older state files acquire a webhook ID on the first successful edit. If you also plan to replace the webhook, first confirm that the stored ID has been recorded by an edit with the old webhook. An unchanged cycle can skip that edit.

[Change detection](architecture.md#change-detection) runs before artwork is fetched. The time shown on an unchanged live card stays at the last update. A deleted current card is only discovered on an attempted edit.

## The message

The message is a [Components V2](https://discord.com/developers/docs/components/reference) card, one container in the accent colour:

```
<logo> **CINEMA CLUB**                                  [logo_url]
## New on Plex                      (links to the Plex server)
-# Week 51 · December 14–20
[ the weekly image ]
[ <Plex> Open in Plex ]  [ 🎬 Night Train ]
──────────────────────────
-# <Plex> Updated 5 minutes ago
```

- **Author line**: `author` (default `branding.name`) with an optional `author_emoji`. Components V2 has no author icon, so a small logo there has to be a custom emoji: upload your logo as a server emoji (128 px, round looks like an embed author icon) and use it as `author_emoji`.
- **Buttons** are links only. A plain channel webhook may not send buttons that do something on click. That would need a bot. "Open in Plex" goes to the server, the second button to the title in the large spot, with the `emoji` of its library. Both need the Plex server ID, read at publish time. The title link also requires a featured item with a rating key. Button labels are limited to 80 characters.
- **Footer**: a Discord timestamp, so every reader sees "5 minutes ago" in their own language and time zone. After the rollover it reads "Week closed" with the date.
- **Alt text** of the image lists the featured title and library rows, deduplicated and truncated to 1,024 characters. It omits calendar cards.

The heading and author escape Markdown, so `*batteries not included` stays literal.

## Requests

All calls go to `https://discord.com/api/v10/webhooks/{id}/{token}`:

| Call | When | Notes |
|---|---|---|
| `GET` | `marquee check`, `marquee doctor` | validates the URL |
| `POST ?wait=true` | first post of a week | `wait=true` returns the message id, which is stored in `state.json` |
| `PATCH /messages/{id}` | changes | replaces card and image |

POST and PATCH use `multipart/form-data` with the image as `files[0]` and a `payload_json` part. A minimal illustration of a silent first post follows. The application adds a header, optional buttons and footer.

```json
{
  "components": [{
    "type": 17,
    "accent_color": 15048717,
    "components": [{
      "type": 12,
      "items": [{"media": {"url": "attachment://marquee-2026-w51.png"}}]
    }]
  }],
  "allowed_mentions": { "parse": [] },
  "attachments": [{ "id": 0, "filename": "marquee-2026-w51.png" }],
  "flags": 36864
}
```

The image is referenced from the card as `attachment://marquee-2026-w51.png`. Both `POST` and `PATCH` carry `?with_components=true`. Without it a channel webhook silently drops the components.

- `attachments` lists exactly the files that should remain. On an edit Discord would otherwise *append* the new image to the old one. Listing only the new upload replaces it.
- `allowed_mentions.parse: []`: a title can never ping anyone.
- `flags`: `32768` (*IS_COMPONENTS_V2*) always, plus `4096` (*SUPPRESS_NOTIFICATIONS*) on the first post when `silent: true`. Edits never notify.
- An edit also sends `content: null` and `embeds: []`. That turns a message from an older marquee (text plus image) into the card in place; Discord only allows the V2 flag on a message without text.

## Errors

The client uses a 30-second timeout and at most five attempts. For retryable transport errors and server errors on reads or edits, it waits two seconds times the attempt number. POST retries transport failures only for connection errors, connection timeouts and pool timeouts. Other transport failures can leave delivery uncertain.

| Response | Meaning | marquee does |
|---|---|---|
| 429 | rate limited | uses the JSON `retry_after`, the `Retry-After` header or two seconds, plus 0.25 seconds. Delays outside 0–60 seconds stop the retry |
| 5xx or dropped response | Discord may have processed the request | reads and edits retry with backoff. An unconfirmed post pauses new posts for that week |
| 404 / code 10008 *Unknown Message* | someone deleted the message | replaces a current card on its next edit. Leaves deleted archives alone |
| 404 / code 10015 *Unknown Webhook* | the webhook was deleted | stops with a clear error. Create a new webhook |
| 401 / 403 | wrong token in the URL | stops with the HTTP error |

## Recovering an unconfirmed post

Discord may create a message even when the response never reaches marquee. Before a new post, marquee writes `post_uncertain: true` to that week in `state.json`. A confirmed post saves the message ID and clears the marker. A definite rejection or a connection failure before sending also clears it. An interrupted process, HTTP 5xx, lost response or missing message ID leaves the marker in place. This prevents a second post after a restart. The next week can still start normally.

1. Stop the instance and back up `state.json` in the data directory.
2. Check the channel for the week named in the error. If the card exists, enable Developer Mode in Discord, copy its message ID and set that week's `message_id` to the ID as a quoted string. If you have confirmed there is no card, leave `message_id` as `null`.
3. Set `post_uncertain` to `false` and `hash` to `null` in that same week. Keep the rest of the state intact.
4. Restart the instance. The current week will edit the confirmed message or post once if its ID was empty.
