# Build, test and release

[GitHub Actions](../.github/workflows/ci.yml) run on pull requests, pushes to `main`, tags matching `v*` and manual dispatch. Only pushes publish images. The [Pages workflow](../.github/workflows/pages.yml) is separate and runs only on manual dispatch. See [site publishing](site.md#github-pages).

## What runs

The test jobs install with `uv sync --locked --extra dev`, check Ruff lint and formatting, run pytest with Chromium enabled and render a demo for every locale. GitHub tests Python 3.12 and 3.13 and keeps the demo posters as an artifact.

The image jobs check release tags against the version in [pyproject.toml](../pyproject.toml). The [image smoke test](../.github/scripts/smoke.sh) checks the installed CLI version, license files and a German demo render without networking. It runs as a non-root user with a read-only root filesystem and no Linux capabilities.

GitHub builds and tests natively on amd64 and arm64. The [first-start check](../.github/scripts/compose-init.sh) creates dummy secret files, runs `marquee init` through Compose and compares the generated config with the shipped example. It then runs `marquee doctor --offline` with networking disabled. Trivy blocks publication if either architecture has a fixable critical vulnerability. Each native build exports an OCI archive with an SBOM and BuildKit provenance. Skopeo loads its native image for testing. Push runs retain the tested archives for one day. After the archives expire, rerun all jobs to retry publication. The publish job copies both archives to GHCR by digest and combines them into a multi-platform index without rebuilding.

GitHub uses its built-in token with `packages: write` only in the publish job. Direct GitHub Action references use full commit SHAs. Review Dependabot updates against the upstream release commit. Checkout credentials are discarded after checkout. Native ARM runners must be available to the repository.

## Dependencies

[uv.lock](../uv.lock) is the single lockfile for CI and the [Docker build](../Dockerfile). Docker installs runtime dependencies and the project in a separate build stage. The final image contains the installed application, Chromium, its system dependencies and license files.

After changing dependencies, run `uv lock` and commit the updated lockfile. Use `uv lock --upgrade` for a deliberate refresh. [Dependabot](../.github/dependabot.yml) checks Python packages, Docker images and GitHub Actions weekly.

To repeat the core checks locally with Python 3.12 or 3.13 and Docker Compose:

```bash
uv sync --locked --extra dev
uv run --locked --extra dev playwright install --only-shell chromium
uv run --locked --extra dev ruff check .
uv run --locked --extra dev ruff format --check .
MARQUEE_BROWSER_TESTS=1 uv run --locked --extra dev pytest
docker build -t marquee:smoke .
sh .github/scripts/smoke.sh marquee:smoke "$(python3 -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')"
sh .github/scripts/compose-init.sh marquee:smoke
```

The Compose check needs a local Docker daemon that can bind-mount the temporary directory. It creates a separate Compose project and removes it on exit.

## Image tags

| Trigger | Tags |
|---|---|
| Push to `main` | `edge`, `sha-<commit>` |
| Tag `v1.2.3` | `1.2.3`, `1.2`, `latest` |
| Pull request or manual run | Build and test only |

The SHA tag uses an abbreviated commit ID. GitHub uses the metadata action’s short SHA.

The publish job checks the remote branch tip before publishing `edge` to avoid overwriting it from stale runs. GitHub also cancels superseded runs for the same event and ref.

## Releasing

1. Set the same version in [pyproject.toml](../pyproject.toml) and [src/marquee/__init__.py](../src/marquee/__init__.py). Run `uv lock`, review the diff and commit the version changes with `uv.lock`.
2. Push to `main` and wait for CI. Use a stable vMAJOR.MINOR.PATCH tag for that tested commit, for example with `git tag v0.2.0`, then push only that tag with `git push origin v0.2.0`. Use stable tags in ascending order because each release updates `latest`.
3. After the first GitHub release, make the GHCR package public. Verify an anonymous pull of `ghcr.io/nichtlegacy/marquee:latest` before announcing the Compose or Unraid installation. Check both architectures with `docker buildx imagetools inspect ghcr.io/nichtlegacy/marquee:latest`.

## Python package

Build a wheel with `uv build --wheel` from a plain checkout path. Some Hatchling versions expand brackets in parent directory names as glob syntax, which can omit the license files. Before distributing a wheel, inspect it with `python -m zipfile -l dist/marquee-0.1.0-py3-none-any.whl` (adjust the version) and verify that both `dist-info/licenses/LICENSE` and `dist-info/licenses/NOTICE` are present. Docker also installs these files directly under `/app`.
