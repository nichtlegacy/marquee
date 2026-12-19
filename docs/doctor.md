# Diagnose a marquee installation

Run the command **inside the same environment as the scheduled service**, with its mounts, user and credentials. It prints results as each check finishes and never sends or edits a Discord message.

```bash
# Docker Compose, before starting the service
docker compose run --rm marquee doctor

# Running container, including Unraid
docker exec marquee marquee doctor

# Local checkout, no external requests
marquee -c config.yml doctor --offline
```

A successful offline check covers configuration, local storage and a fictional render. Configuration references must still resolve. Offline mode does not validate live library names, credentials or every template placeholder. Run again without `--offline` to check the services. Use [`render`](operations.md) for a preview with real media.

## Reading the report

- **PASS** means this check succeeded.
- **FAIL** includes a next step. Independent checks continue after failures.
- **SKIP** means a service is disabled, offline mode is active, or a required earlier check failed.

| Exit | Meaning |
| --- | --- |
| 0 | All enabled checks passed. Skips are allowed. |
| 1 | At least one local or service check failed. |
| 2 | The configuration could not be loaded or the command was invalid. With a broken config, the browser test still runs, but no services are contacted. |

### Local checks

| Check | What to do if it fails |
| --- | --- |
| Config | Check the YAML line or field path, missing environment variables and secret file permissions. Set either `NAME` or `NAME_FILE` for a credential. Use `marquee init` only if you need a new example. |
| Timezone | Use an IANA name such as `Europe/Berlin`. Verify that the runtime has timezone data. |
| State | Create the directory mounted at `state_dir` and grant the displayed UID write access. The probe creates and removes a temporary file and loads an existing `state.json` without changing it. Back up damaged state before recovery to avoid duplicate posts. For an unconfirmed post this week on the configured webhook, follow [Discord recovery](discord.md#recovering-an-unconfirmed-post). |
| Poster assets | When using `assets`, mount the configured directory with read and traversal permission. Individual poster files are not scanned. |
| Chromium | The real renderer creates a temporary PNG from a built-in demo. Check temporary storage, then reinstall the matching Playwright browser and dependencies or rebuild the image. |

### Service checks

Each configured service receives a single GET with a six-second HTTP timeout per operation, no retries and no redirects. A redirect usually means the configured base URL must point directly to the API. HTTP 401 or 403 usually means missing access. A 429 means to wait before trying again.

| Service | Scope |
| --- | --- |
| Plex | Read accessible library sections. Match each library by title or key in configuration order, starting at **Library 1**. Confirm movie or show type and the matching Radarr or Sonarr assignment. Run `marquee libraries` to inspect names and keys. |
| TMDb | Read the API configuration with the read token. |
| Radarr and Sonarr | Read the system status of each configured instance. |
| Seerr | Request a single results page limited to one entry to verify access to the request API. No request details are printed. |
| Discord | Look up webhook metadata. This confirms read access only. It cannot prove that a future message or attachment will be accepted. A missing webhook means render-only mode. |

The report omits credentials, service URLs and response bodies. Check local paths and instance names before sharing output. `doctor` is intended for setup and troubleshooting. Use [healthcheck](operations.md#health-checks) for routine monitoring of the last successful cycle. The [API reference](api.md) lists the requests used during normal collection.
