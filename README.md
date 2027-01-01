# d00vy's Backlog Buster

A self-hosted, single-user game-library picker for people who want to play the games they already own.

- Combine Epic, GOG, Amazon and Steam titles.
- Filter your library and rotate three recommendations at a time, including handheld, desktop and couch play modes.
- Keep playing and finished status independent of ownership and playtime.
- Optionally reconcile new Free Games Claimer activity against your owned library.
- No runtime dependencies beyond Python and your browser.

## Quick start

With Docker and Docker Compose v2 installed:

```sh
git clone https://github.com/d00vy/backlog-buster-library.git
cd backlog-buster-library
docker compose up --build -d
```

Open [http://127.0.0.1:8097](http://127.0.0.1:8097). Choose **Import catalog / backup** and select [the fictional sample catalog](examples/catalog.synthetic.json), or import your own.

**Keep the app private.** It has no built-in authentication or TLS. The supplied Compose file binds only to loopback and stores state in a named volume. Use an SSH tunnel or authenticated private HTTPS ingress for remote access.

## Import and update your library

The helper scripts read Linux Heroic caches and can include a sanitized Steam owned-games export.

```sh
python3 scripts/export_library.py --output my-catalog.json
python3 scripts/sync_catalog.py --url http://127.0.0.1:8097
```

Import the exported JSON through the UI, or use the sync script to merge directly. Incoming metadata is refreshed, manual progress is preserved, and existing ranked priorities survive an Unranked import. Claims are not assumed to prove playable ownership. Steam games with more than 60 minutes of recorded playtime are marked **Played / unknown**, not Finished. Manual status takes precedence.

See [Library and launcher tools](docs/library-tools.md) for Steam export, optional Free Games Claimer polling and separate dry-run category utilities.

## Play modes

Handheld, desktop and couch/streaming are overlapping filters. Entries remain unknown until supported by evidence or manually selected; no genre-based guesses. Open the mode details on a card for per-store Yes / No / Auto overrides, or import a local evidence file. See [Play mode evidence](docs/library-tools.md#play-mode-evidence).

## Backups

Export the catalog and progress before upgrades. For a complete copy including the claim inbox, stop the container and back up its data volume. `docker compose down` preserves data; `down -v` deletes the volume.

The browser file-preview mode is separate from the server's library; failed server saves are never redirected to browser storage.

## Development

The server and UI live in `app/`, local library tools in `scripts/`, and regressions in `tests/`. See [Development and testing](docs/development.md) for local tests, container CI and image tags.

MIT licensed; see [LICENSE](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md).
