# Development and testing

The application runtime is Python standard library and plain HTML/CSS/JavaScript. The container builds from `app/`; when running directly from source, `python3 app/app.py` uses the repository's `data/` directory by default. Keep this folder, launcher exports and local environment files private.

Run regressions with Python 3.12+ and Node.js:

```sh
python3 -m unittest discover -v
node tests/test_status.js
node tests/test_persistence.js
```

Tests use temporary directories, synthetic launcher data, loopback HTTP requests and simulated network failures. No real launcher or claim endpoint is contacted.

An optional browser smoke uses Python Playwright 1.52.0 and a Chromium test browser:

```sh
python3 -m venv .ci-venv
.ci-venv/bin/python -m pip install playwright==1.52.0
.ci-venv/bin/python -m playwright install chromium
.ci-venv/bin/python tests/browser_smoke.py
```

The GitHub Actions workflow validates pull requests with unit, JavaScript, Docker and real browser tests. Successful current-main runs publish the exact tested container image:

- `ghcr.io/d00vy/backlog-buster-library:latest`
- `ghcr.io/d00vy/backlog-buster-library:sha-<full-commit-sha>` for a specific tested build.

Only the publishing job can write packages. To use the prebuilt image rather than building from source, set the service's image to the desired tag and remove its `build: .` setting. Preserve named volume, Host allowlist and private ingress. The app is unauthenticated; all clients able to reach it can read and change the full library.

The server stores atomic JSON with revision conflict checks in `/data/state.json` (when present). For full-state backups including claims, stop the container and back up its private volume; preserve file ownership when restoring and verify in an isolated instance. UI imports merge catalog and newer manual status but never replace server-owned claims.
