# Unraid

[unraid/marquee.xml](../unraid/marquee.xml) is a Docker template for Unraid’s *Docker* tab. It points to `ghcr.io/nichtlegacy/marquee:latest`. Confirm that the image is available to your host before installing. For an unreleased checkout, use the [local Compose build](operations.md#docker-compose).

## Install

1. Create the appdata folders with the owner Unraid containers use (`nobody:users`, 99:100), in the Unraid terminal:

   ```bash
   mkdir -p /mnt/user/appdata/marquee/data
   chown 99:100 /mnt/user/appdata/marquee /mnt/user/appdata/marquee/data
   ```

2. Copy the XML template to `/boot/config/plugins/dockerMan/templates-user/my-marquee.xml` and choose *marquee* under *Docker → Add Container → User templates*. Preserve any existing custom template before replacing it.
3. Enter the Plex URL, Plex token and TMDb read token. Leave the webhook blank for the first preview. Optional services and branding are under *Show more settings*.
4. Choose *Apply*. If no configuration exists, marquee writes `/mnt/user/appdata/marquee/config.yml`. It can start cycling automatically once the file is valid.
5. Edit the library names and labels, locale and `timezone` in the YAML. The template’s `TZ` variable alone does not change the weekly schedule.

## Verify the installation

Run `docker exec marquee marquee doctor --offline` to test storage and the browser. Run `docker exec marquee marquee doctor` to include the services. Both checks leave Discord untouched. See the [diagnostic guide](doctor.md) for exit codes.

With the webhook still blank, run `docker exec marquee marquee render --out /data/preview.png`. Inspect the file in the mapped data directory. When ready, add the Discord webhook URL in the template and apply the change. Check the logs for a successful cycle. An empty week waits for a visible title. Use separate data directories for test and production channels.

## What the template sets

| Setting | Value | Why |
|---|---|---|
| Config | `/mnt/user/appdata/marquee` → `/config` | `config.yml` |
| State | `/mnt/user/appdata/marquee/data` → `/data` | message ids, hero history. Losing it can cause duplicate posts |
| Poster assets (advanced) | your Posterizarr/Kometa asset folder → `/assets`, read-only | `posters.source: assets`, `posters.asset_dir: /assets` |
| Extra parameters | `--user 99:100 --read-only --tmpfs /tmp:size=512m --shm-size=256m --cap-drop=ALL --security-opt=no-new-privileges:true --memory=1g` + log rotation | Unraid's file owner, read-only container, Chromium's scratch space, no privileges |
| Network | bridge, no ports | marquee only makes outgoing requests |

Tokens are plain container variables here, because that is how Unraid templates work. They are masked in the UI, but visible to anyone with root on the server (`docker inspect`). To use files instead, replace each direct variable with its `*_FILE` equivalent in a custom template. Remove the direct variable entirely. For example, use `PLEX_TOKEN_FILE=/config/secrets/plex_token` with mode 600 and owner 99:100. See [security](security.md).

## Permissions

Check ownership of both directories and existing files. UID 99 needs to read `config.yml` and write the state directory. To create the initial example it also needs write access to the config directory. Correct only the affected paths. Initial configuration failures retry within 30 seconds. State directory failures retry after a minute.

## Updates

Unraid's *Check for updates* sees new image versions on `latest`. Pin a published version in *Repository* if you prefer to update by hand. `state.json` and `config.yml` survive updates. New options get defaults.
