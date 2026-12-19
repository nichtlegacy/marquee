# Operations

## Docker Compose

Use the Docker Compose plugin from the project root. Run `docker compose build` for a local build. The included file also references the `latest` registry tag, which requires a public release for anonymous pulls.

1. Set `user:` in [compose.yaml](../compose.yaml) to the output of `id -u` and `id -g` separated by a colon. Set `PLEX_URL` to a URL reachable from the container.
2. Create all three [secret files](https://docs.docker.com/compose/how-tos/use-secrets/) before the first container command. Run this in Bash as the owner of the config and data folders. Use new files only. The prompt keeps credentials out of shell history. Press Enter at the webhook prompt to create an empty file for preview only.

```bash
mkdir -p config data secrets
chmod 700 secrets
for name in plex_token tmdb_read_token discord_webhook_url; do
  if [ ! -e "secrets/$name" ]; then
    read -rsp "$name: " value && printf '%s' "$value" > "secrets/$name"
    unset value
    echo
  fi
done
chmod 600 secrets/plex_token secrets/tmdb_read_token secrets/discord_webhook_url
```

If you came from the [README](../README.md#docker-compose), return there after creating the files. Otherwise, generate the configuration once. Keep any existing configuration.

```bash
docker compose run --rm marquee init
```

3. Edit the libraries and time zone in `config/config.yml`. Check `locale` and the row labels separately. The example uses German. Run [doctor](doctor.md) and inspect `data/preview.png` before starting the service.

```bash
docker compose run --rm marquee doctor
docker compose run --rm marquee render --out /data/preview.png
```

4. Populate the webhook file when ready to publish. Start the service and check the first cycle.

```bash
docker compose up -d
docker compose logs --tail 50 marquee
```

- Compose mounts secrets at `/run/secrets/<name>`. The process reads them through `<NAME>_FILE`. File ownership matters because local Compose bind mounts preserve host permissions.
- For optional services, create the key files and uncomment the URL, file variable, service secret and top-level secret together.
- Prefer environment variables? `PLEX_TOKEN=…` works as well as `PLEX_TOKEN_FILE=…`. Setting both is an error.

## The container

The image defaults to UID 10001. Compose overrides it with the configured host user, and the Unraid template uses 99:100. Both supplied deployments run with a read-only root filesystem, a temporary `/tmp`, dropped capabilities, no new privileges and a 1 GB memory limit. They expose no ports. See [security and privacy](security.md).

### First start and config changes

The default command is `serve`. It checks the modification time of the configuration file while waiting between cycles.

| Situation | Behavior |
|---|---|
| No config, writable parent | Writes the bundled example and waits for an edit or a retry. If the example is valid, a retry can start publishing without an edit |
| Missing, unreadable or invalid initial config | Logs the problem and retries within 30 seconds or sooner after a file change |
| Edited config | Reloads before the next cycle. An invalid edit leaves the previous valid configuration active |
| State directory unavailable | Logs the problem and retries after a minute |
| Service failure | Logs the failed cycle and tries again on the next interval |

A secret file change alone does not change the YAML modification time. Recreate the service after changing environment variables or secret mounts. Restart it after editing cached translations. To stop publishing immediately, stop the container.

### Health checks

`marquee healthcheck` reads `last_success` from state. It succeeds if the timestamp is no older than three configured intervals. The image and Compose both pass `--allow-fresh`, which also accepts a missing timestamp whenever the config loads. This exception has no age limit. Verify the first successful cycle in the logs or run `docker compose exec marquee marquee healthcheck` without that flag. A successful cycle may have skipped delivery or logged a previous-week archive failure.

## Commands

Put global options before the command, for example `marquee -c config.yml --log-level INFO doctor`. Use `docker compose run --rm marquee COMMAND` for a one-off command or `docker compose exec marquee marquee COMMAND` in a running container. Avoid concurrent publishing runs.

| Command | What it does |
|---|---|
| `marquee init [--force]` | Writes the annotated example config to `--config` |
| [`marquee doctor [--offline]`](doctor.md) | Check config, storage, rendering and optionally service access without posting |
| `marquee check` | Check connections, library totals and directory access. A Plex identity failure can stop later checks. Use `doctor` for independent probes and a browser test |
| `marquee libraries` | Lists Plex libraries with key and type |
| `marquee render [--week 2026-W50] [--out out/preview.png] [--html] [--message out/card.json]` | Write a PNG (default `marquee.png`) without publishing or saving state. `--html` adds HTML. [Message JSON](api.md#preview-a-discord-payload) requires a configured webhook |
| `marquee run [--dry-run] [--out file.png]` | One publishing cycle. `--dry-run` skips archival, delivery and state writes. Add `--out` to also write PNG and HTML, even for an unchanged week |
| `marquee serve` | `run` every `update_every_minutes`, until SIGTERM. A failing cycle is logged and retried next time |
| `marquee demo [--locale de] [--locale-dir DIR] [--libraries movies,shows,kids] [--logo] [--html] [--out file.png]` | Render a fictional week offline. Defaults to English, movies/shows/anime and `marquee-demo.png` |
| `marquee healthcheck [--allow-fresh]` | Check the [age of the last successful cycle](#health-checks). |

Global options include `-c/--config` (or `MARQUEE_CONFIG`), `--log-level` (or `LOG_LEVEL`, default `INFO`), `--version` and `--help`. Use `marquee COMMAND --help` for command options. Without a webhook or `--out`, a regular run plans the week and records success without drawing a poster.

## State

`state.json` in `state_dir`, written atomically:

```json
{
  "live_week": "2026-W51",
  "weeks": { "2026-W51": { "message_id": "…", "webhook_id": "…", "post_uncertain": false, "hash": "…", "hero_library": "Movies", "final": false } },
  "hero_history": ["Movies", "Shows"],
  "last_success": "2026-12-16T22:44:00+00:00"
}
```

Back up this file before changing webhooks or upgrading. Deleting it can cause duplicate posts. If `post_uncertain` is true, follow [Discord recovery](discord.md#recovering-an-unconfirmed-post). Successful non-dry cycles retain up to twelve week records and twelve featured-library entries. The optional `updated` field records the last successful publish time for that week.

## Running without Docker

```bash
uv sync --locked --extra dev
source .venv/bin/activate
playwright install --only-shell chromium
marquee demo --locale en --out demo.png
mkdir -p config data
marquee -c config/config.yml init
```

For a live setup, set `state_dir: ./data` when running from the repository root, edit the libraries and supply the [required variables](configuration.md#environment-references). Run `marquee -c config/config.yml doctor`. See [CI](ci.md) for the test commands.

## Troubleshooting

| Symptom | Cause |
|---|---|
| `config error: environment variables … are not set` | Variable or its `*_FILE` secret not passed to the container |
| `cannot read secret file as UTF-8` | Secret file missing on the host, or not readable for the container user |
| `Plex: library 'X' not found. Available: …` | Use one of the listed names, or the section key |
| `Plex: access denied (401)` | Token wrong or revoked |
| Old movies show up as new | `arr` not set on the library, or the arr cannot find the title by TMDb/TVDB id |
| Posters with overlays | `posters.source: plex` uses what Plex shows. Switch to `tmdb` or `assets` |
| `Target page, context or browser has been closed` | Not enough `/tmp` or shared memory. Keep the tmpfs and `shm_size` from compose |
| Message posted twice | `state_dir` not persistent. Mount `./data` |
