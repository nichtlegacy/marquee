<div align="center">

<img src=".github/images/brand/logo.svg" width="80" height="80" alt="marquee logo: a white letter M framed by a border of amber light bulbs, like a cinema sign">

# marquee

**Turn this week’s Plex additions into a poster for Discord.**
<br>
One self-hosted container updates the same message throughout the week using a channel webhook.

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Playwright](https://img.shields.io/badge/Render-Playwright%20Chromium-2EAD33?logo=playwright&logoColor=white)](src/marquee/render)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)](compose.yaml)
[![Languages](https://img.shields.io/badge/Languages-de%20%C2%B7%20en-6B7280)](docs/localization.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[Website](https://marquee.nichtlegacy.com/) • [Overview](#overview) • [Features](#features) • [Layouts](#layouts) • [Quick start](#quick-start) • [Docker Compose](#docker-compose) • [How it works](#how-it-works) • [Guides](#guides) • [Development](#development) • [Docs](docs/README.md)

<a href=".github/images/layout-three-libraries.png">
  <img src=".github/images/discord.png" width="640" alt="Discord preview of marquee’s weekly post for Cinema Club, with the Plex poster, Open in Plex and Fernwood Station buttons, and the last update time. Open the full-size poster.">
</a>

</div>

## Overview

marquee gives people who share a Plex server a weekly guide to what arrived. It reads the libraries you choose, ranks the titles, renders a PNG and posts it in Discord. The first visible title starts a new message. Later additions update it in place. At the Monday rollover the previous poster stays in the channel as an archive.

A single YAML file controls the libraries, filters, language and branding. The service only reads from Plex, TMDb and any optional sources you enable. Discord is the only publishing destination.

[Try the offline demo](#quick-start) · [Check an installation](docs/doctor.md) · [Browse the documentation](docs/README.md)

## Features

- **One post per week.** A Discord webhook updates the poster in place. Optional buttons open your Plex server and the featured title. Posts are silent by default.
- **Your libraries.** Choose one to five movie or show libraries. Set their labels and decide which can supply the featured title. English and German are built in.
- **Selection.** Ratings, freshness and popularity determine the rows. The featured title competes against its library’s median. Seerr requests can give it a bonus.
- **Upgrade detection and calendar.** Connect Radarr or Sonarr to filter known re-imports and show upcoming releases, premieres and finales.
- **Artwork.** Use TMDb, Plex or local posters. If a title logo is missing, marquee fits the title as text. Rating marks depend on the metadata available in Plex.

## Layouts

The example above shows three libraries. With two visible rows, the calendar can show twice as many upcoming releases. You can also swap anime for another library, such as kids’ shows.

<table>
  <tr>
    <td width="50%"><img src=".github/images/layout-two-libraries.png" alt="Demo poster with two library rows, movies and shows, and two rows of next-week cards."></td>
    <td width="50%"><img src=".github/images/layout-kids.png" alt="Demo poster with movies, shows and kids' shows as rows and one row of next-week cards."></td>
  </tr>
  <tr>
    <td align="center"><sub>Movies · shows, next week ×2</sub></td>
    <td align="center"><sub>Kids' shows instead of anime</sub></td>
  </tr>
</table>

[Compare layouts](docs/layout.md) or open the [interactive preview](https://marquee.nichtlegacy.com/) to switch languages and libraries.

## Quick start

### Preview without credentials

From a checkout with Docker installed, render a fictional week. The build downloads dependencies. The demo itself runs offline.

```bash
docker build -t marquee .
docker run --rm --network none --user "$(id -u):$(id -g)" -v "$PWD:/out" marquee demo --locale en --out /out/demo.png
```

Open `demo.png`. Try `--locale de` or `--libraries movies,shows,kids` for another edition.

### Docker Compose

You need a Plex URL and token, a TMDb API read token and a [Discord webhook](docs/discord.md) for publishing. Using Unraid? Follow the [template guide](docs/unraid.md).

From the repository root, use the included [compose.yaml](compose.yaml). Its core settings are shown below. The full file also configures health checks, log rotation and optional services.

```yaml
services:
  marquee:
    image: ghcr.io/nichtlegacy/marquee:latest
    build: .
    restart: unless-stopped
    user: "1000:1000"
    environment:
      TZ: Europe/Berlin
      PLEX_URL: http://plex:32400
      PLEX_TOKEN_FILE: /run/secrets/plex_token
      TMDB_READ_TOKEN_FILE: /run/secrets/tmdb_read_token
      DISCORD_WEBHOOK_URL_FILE: /run/secrets/discord_webhook_url
    secrets: [plex_token, tmdb_read_token, discord_webhook_url]
    volumes:
      - ./config:/config
      - ./data:/data
    read_only: true
    tmpfs: ["/tmp:size=512m"]
    shm_size: 256m
    cap_drop: [ALL]
    security_opt: ["no-new-privileges:true"]
    mem_limit: 1g

secrets:
  plex_token: {file: ./secrets/plex_token}
  tmdb_read_token: {file: ./secrets/tmdb_read_token}
  discord_webhook_url: {file: ./secrets/discord_webhook_url}
```

1. Set `user` to your host UID and GID and `PLEX_URL` to an address reachable from the container. Create the [three secret files](docs/operations.md#docker-compose) before running a Compose service. Leave the webhook file empty for a preview-only setup.
2. Build from the checkout and generate the [annotated config](config.example.yml) once.

```bash
docker compose build
docker compose run --rm marquee init
```

3. Edit `config/config.yml`. Match the Plex library names, choose labels and set `locale: en` for English. Check the time zone and [run diagnostics](docs/doctor.md).

```bash
docker compose run --rm marquee doctor
docker compose run --rm marquee render --out /data/preview.png
```

4. Inspect `data/preview.png`. Everyone in the destination channel can see the uploaded poster. When ready, set the webhook secret and start the scheduler.

```bash
docker compose up -d
```

By default marquee checks hourly and rolls over on Mondays at 03:00 local time. Keep `./data` across updates so it can find the existing message.

## How it works

```mermaid
flowchart LR
  sources["Plex · TMDb<br/>Radarr · Sonarr · Seerr"] --> rank["Collect and rank"]
  rank --> plan{"Publish?"}
  plan -->|Yes| png["Render PNG"]
  png --> discord["Post or edit in Discord"]
  plan -->|No| state[("Local state")]
  discord --> state
```

marquee compares the selection with the saved state before downloading artwork. An unchanged live post skips the render and Discord edit. When an update is due, Python collects the images and Chromium renders the poster offline.

## Guides

| Task | Documentation |
|---|---|
| Set up libraries, artwork and branding | [Configuration](docs/configuration.md) · [Layout](docs/layout.md) · [Localization](docs/localization.md) |
| Understand which titles appear | [Selection and scoring](docs/selection.md) |
| Operate the service | [CLI and state](docs/operations.md) · [Doctor](docs/doctor.md) · [Discord recovery](docs/discord.md#recovering-an-unconfirmed-post) |
| Review access and data flow | [Security](docs/security.md) · [API integrations](docs/api.md) · [Architecture](docs/architecture.md) |

## Development

Use Python 3.12+ and uv for a [local checkout](docs/operations.md#running-without-docker). See [tests and releases](docs/ci.md) and [landing page assets](docs/site.md).

See [Contributing](CONTRIBUTING.md), [Security](SECURITY.md) and the [changelog](CHANGELOG.md).

## License and credits

[MIT License](LICENSE) © 2026 nichtlegacy. See [NOTICE](NOTICE) for scope and credits.

marquee is independent of Plex, Discord, IMDb and Rotten Tomatoes.

<img src="src/marquee/render/assets/logos/tmdb.svg" alt="TMDB" width="72">

This product uses the TMDB API but is not endorsed or certified by TMDB.

<p align="center"><sub>Built by <a href="https://github.com/nichtlegacy">nichtlegacy</a></sub></p>
