# d00vy's Backlog Buster 0.1.3

An independently built personal project: a small single-user game-library picker for people who want to play their games rather than just collect them. It groups same-title entries across Epic, GOG, Amazon and Steam, keeps manual progress separate from ownership and playtime, and rotates recommendations using browser-local history. Python standard library, SQLite-free atomic JSON storage, plain HTML/CSS/JavaScript; no runtime package installation.

The original application code and documentation are licensed under MIT (see [LICENSE](LICENSE)). The standalone app does not include any user's library or claim data.

## Quick start

Requirements: Docker Engine and Docker Compose v2. No external network services are required during runtime. Building the image pulls the official Python 3.13 slim base from Docker Hub. The application has no authentication or TLS of its own.

```sh
docker compose config
docker compose up --build -d
docker compose ps
curl --fail http://127.0.0.1:8097/health
```

Open **http://127.0.0.1:8097/**. The default catalog is empty. Choose “Import catalog / backup” and select `examples/catalog.synthetic.json` or `examples/state.synthetic.json` to explore with entirely fictional data. The first import will merge rather than discard records. Use `docker compose down` to stop; **do not use `down -v` unless you intentionally want to remove saved progress.**

The HTTP page uses the server backlog only: if the server cannot initialize, imports and edits are disabled with a visible explanation. Failed writes are never redirected to browser storage. A separately opened local `index.html` file is an explicit browser-local mode, not a backup of the server. It reports storage errors and preserves the previous state if a local write cannot be saved. If a server write cannot be confirmed, reload before retrying. A stale revision reloads the latest valid server state.

The host port is published **only on IPv4 loopback** by default; the process listens on all interfaces *inside its isolated container*. Named volume `backlog-data` contains the persistent state. The container uses UID/GID 10001, read-only root filesystem, no added privileges and all Linux capabilities dropped. Optional .env variables are documented in `.env.example`; the app runs without that file. Keep host allowlist values `localhost,127.0.0.1` for local use and health checks.

**Do not expose this unauthenticated app to WAN, guests, arbitrary tailnets or shared networks.** Loopback binding and Host/Origin checks mitigate accidental exposure and browser cross-origin writes, not authenticate users. All clients able to reach the service can read/write the entire library. For access from a trusted remote machine use an SSH tunnel rather than widening the binding, or deliberately place it behind authenticated HTTPS ingress and review the host allowlist/network separately. Never expose the Docker socket.

## Import real libraries

Use local Heroic launcher caches and an optional separately obtained, sanitized Steam owned-games export. The exporter reads only the relevant cache/config files, not launcher passwords or session files. It never edits the launcher, but the exported game IDs, titles, tags, installation flags and playtime are personal library data: keep them private. It supports Linux Heroic's conventional `~/.config/heroic` directory, not every Flatpak or platform-specific layout; pass `--home` as a home-shaped collection of those paths.

```sh
python3 export_library.py --output my-catalog.json
python3 export_library.py --steam-export /path/to/sanitized-steam-export.json --output my-catalog.json
python3 sync_catalog.py --url http://127.0.0.1:8097 --steam-export /path/to/sanitized-steam-export.json
```

The Steam file format is `{"games":[{"appid":999999,"name":"Synthetic Example","playtime_forever_minutes":0}]}`. This tool does not fetch Steam remotely or ask for an API key. Optionally specify `--steam-collections /path/to/cloud-storage-namespace-1.json` to read your own Steam collection tags from an explicitly selected file. The importer skips absent Heroic provider caches. Review priority categories yourself; the tool doesn't guess what you own or adjust launcher settings.

New stable storefront IDs are merged, existing metadata refreshed, explicit ranks kept when incoming ranks are Unranked, manual progress preserved. Automatic inference: a Steam title with strictly more than 60 numeric minutes, or Heroic Played/Finished history, becomes Played / unknown, never Finished; manual status overrides it. Titles group by normalized names; different editions remain distinct unless names match. Recommendation filters use locally supplied categories/tags and pick history is per browser/filter, not synchronized. Claims never become recommendations without confirmed ownership.

## Optional Free Games Claimer

Disabled by default (empty `FGC_URL`). If you already run a trusted compatible [Free Games Claimer](https://github.com/feldorn/free-games-claimer), set `FGC_URL` to **your own** trusted HTTPS base endpoint, and optionally `FGC_POLL_SECONDS` (default 86400, minimum 300). The backend polls GET `/api/activity?limit=250` after startup, then periodically. Confirm your particular FGC build has this endpoint. Only successfully claimed activity is reconciled. No tokens, account logins, sessions, config or write methods, no redirects, bounded response, normal TLS verification. Poll failures remain visible without adding games; never disable TLS checks. Claims are a separate server-owned inbox; verified non-PC exclusions retain their date and are retired if a PC title is imported.

## Backup and restart

Export catalog + progress from the UI before upgrades. Import restores/merges catalog and newer manual status; **server-owned claims are not overwritten by UI imports**. For a complete same-instance restoration including claims, stop the container and back up its private named volume or copy `/data/state.json` (if present). Preserve file ownership and permissions when restoring, and verify the volume contents on a separate isolated instance first. JSON writes are atomic with optimistic revision conflict checks; no database or migration beyond schema 1 is included.

## Development and testing

Requires Python 3.12+ and Node.js for the zero-dependency UI regression script. Node is not included in the runtime image.

```sh
python3 -m unittest discover -v
node test_status.js
node test_persistence.js
```
`test_http.py` starts a disposable loopback process with temporary data, checks fresh defaults, HTTP routes, merge-compatible state persistence after restart, validation, revision conflict, untrusted Host/Origin, server-owned claims, disabled polling and a local invalid-config failure. No user library, live FGC, or home network is contacted. Node tests run actual served page logic, including status, claims, import rank preservation, and rotation. Sample data are fictional; do not commit real catalog, backups or local configuration. An optional test-only real Chromium smoke is provided in `browser_smoke.py`. It creates a disposable loopback server and fictional test catalog, exercises the file chooser, rotating picks, manual status, repeat import, JSON download, startup and save failures, and persistence. Install Python Playwright 1.52.0 and its Chromium test browser in a separate environment, or use `CHROMIUM_PATH=/path/to/chromium python3 browser_smoke.py` with an existing compatible browser. The app itself does not require Playwright.

Pull requests automatically run the existing read-only unit, JavaScript, Docker, browser and persistence tests with fictional data; no real FGC endpoint or user catalog is contacted. Successful pushes or manually triggered runs on current `main` publish the exact tested container at `ghcr.io/d00vy/backlog-buster-library:latest` and `ghcr.io/d00vy/backlog-buster-library:sha-<full-commit-sha>`. The SHA tag supports rollback. Only the publishing job can write packages; the temporary tested-image artifact is retained one day. No production deployment or private data is involved. Once public image availability has been verified, substitute the GHCR image and remove `build: .` in your own Compose deployment, preserving named volume, Host allowlist and private ingress. The original Docker, browser and persistence tests [passed for the branded release code](https://github.com/d00vy/backlog-buster-library/actions/runs/53039866506).

## Licensing and dependencies

No external Python or JS requirements, CDN assets or third-party fonts. Python distribution and its standard library are governed by their own PSF license and included notices; the upstream base image contains separately licensed OS packages. The optional FGC link identifies a separate project (not a bundled dependency). The original application source and documentation use MIT; see [LICENSE](LICENSE). Separate third-party license and notice information is in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). 

The package is intentionally separated from the operational lab configuration and contains no copied Git history, host-specific routes, network identifiers, credentials or live data.
