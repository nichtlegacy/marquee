# Security and privacy

marquee runs as a client. It needs outbound access to the [configured services](api.md) and exposes no listening port. The scheduled publisher writes local state and can create and edit messages with one Discord webhook.

## Choose the audience first

Anyone who can read the channel can see the uploaded poster, including artwork, titles, summaries, library labels, counts and upcoming releases. Plex account permissions still apply when opening Plex links. They cannot hide parts of a Discord attachment. Older posts remain available after rollover.

- Share only libraries suitable for every channel member. Prefer a Plex account with access limited to those libraries.
- Check the scope of each Radarr or Sonarr instance. The calendar comes from the entire linked instance and can include titles outside the selected Plex library. Disable `display.next_week` if that would disclose other content.
- Seerr requester IDs are counted in memory. The poster does not list requesters. Disable `hero.seerr_bonus` to skip this collection during regular runs.
- Plex links expose the server identifier and potentially the item key. Set `discord.plex_button: false` to omit the buttons and headline link. Use public, credential-free image URLs for the Discord avatar and logo.

## Keep credentials separate

Use [Compose secrets](operations.md#docker-compose) or files readable by the container user. Keep the secrets directory private (mode 700) and its files at mode 600. Remove the direct variable when using its `_FILE` equivalent, even if the direct value is empty. Unraid masking only hides values in the form. Container administrators can inspect environment variables.

Use a TMDb read token. The application only sends GET requests to its data sources, but an API key can grant other privileges outside marquee. Treat the full webhook URL as a password. Do not put credentials in service URLs, screenshots, issue reports or committed examples.

Use trusted, direct service URLs and HTTPS where possible. HTTP sends credentials in clear text on that network. Regular source clients follow redirects. Custom authentication headers can reach a redirect destination. Avoid login portals and redirects to other hosts. The stricter [doctor probes](doctor.md) reject redirects.

## Limit filesystem and network access

- The provided Compose and Unraid settings use a non-root user, read-only root filesystem, temporary storage, dropped capabilities and no new privileges. A plain Docker invocation needs its own runtime options.
- Mount only the configuration, state and any required artwork. Keep artwork read-only. Asset patterns expand into filesystem paths and can include library metadata. They are not confined to `asset_dir`. Use trusted patterns and metadata, prefer ID-based paths and keep unrelated files outside the container.
- Python downloads artwork. The renderer inlines images and blocks Chromium page requests other than data and about URLs. A live render still contacts the sources. The [offline demo](../README.md#preview-without-credentials) works with networking disabled.
- Treat exported HTML, PNGs, message JSON, logs and backups as private. HTML includes embedded images. Logs can reveal titles, library names and paths. Review diagnostic output before sharing it.

## Rotate credentials and recover

1. Stop the publisher before changing the destination or restoring state. Back up the configuration and data directory securely. Keep only one writer per state directory.
2. Revoke exposed credentials at their source. Replace the mounted secret or environment value. If the webhook leaked, replace it in Discord and inspect the channel for unexpected posts.
3. Recreate the container after environment or secret mount changes. Run [doctor](doctor.md) with the new settings before restarting scheduled delivery. An invalid YAML edit can leave a running instance using its previous configuration.
4. A new webhook ID starts a new message. For an uncertain delivery, [reconcile the existing message](discord.md#recovering-an-unconfirmed-post) before restarting. Restoring stale state can cause duplicates.

For an incident involving posted media, review and remove affected messages in Discord as needed. Revoking the webhook does not remove existing posts or downloaded copies.
