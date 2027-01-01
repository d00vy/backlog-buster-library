# Library and launcher tools

## Export or sync

The application starts without a user library. The import tools read the relevant Linux Heroic cache/config files under the conventional user configuration directory. They never modify your launchers. Alternative layouts can supply a home-shaped directory with `--home`. Exported titles, storefront IDs, tags, installation flags and playtime are private data.

```sh
python3 scripts/export_library.py --output my-catalog.json
python3 scripts/export_library.py --steam-export /path/to/steam_library.json --output my-catalog.json
python3 scripts/sync_catalog.py --url http://127.0.0.1:8097 --steam-export /path/to/steam_library.json
```

The Steam owned-games input format is `{"games":[{"appid":999999,"name":"Fictional Game","playtime_forever_minutes":0}]}`. The separate optional Steam API exporter can produce that file; it requests your own Steam Web API key privately and does not store it or your account identifier. Supply the SteamID64 of the account you are authorized to query:

```sh
python3 scripts/export_steam_library.py --steamid YOUR_STEAMID64 --output steam_library.json
```

Optionally add `--steam-collections /path/to/cloud-storage-namespace.json` to the import tools to read tags from an explicitly selected Steam collection file. The app groups normalized exact-title matches; different editions may remain separate. Catalog updates merge stable store IDs, preserve existing ranked priorities if the incoming rank is Unranked, and keep explicit statuses.

## Optional launcher category writers

These standalone tools are adapted from the original launcher organization project. They do not automatically rank games or need a connection to Backlog Buster. Supply your own reviewed mapping; no personal category mappings are included.

**Always test against a copy first.** Fully exit the relevant launcher before applying. Both category writers default to a dry run and report only proposed category counts; an explicit `--apply` writes changes after making a private backup. These tools merge explicit assignments rather than infer play status or move titles between categories. Keep mappings and backups private.

Example Heroic mapping (fictional IDs):

```json
{"Should Definitely Play":["example-game_legendary"],"Adventure":["another-game_gog"]}
```

```sh
python3 scripts/apply_heroic_categories.py --config /path/to/heroic-store-config.json --mapping /path/to/mapping.json
# Once reviewed and the launcher is closed, repeat with --apply.
```

Example Steam mapping (fictional numeric app IDs):

```json
{"- Worth Trying":[999999],"- Maybe Someday":[999998]}
```

```sh
python3 scripts/apply_steam_priority_collections.py --config /path/to/cloud-storage-namespace.json --mapping /path/to/mapping.json
# Once reviewed and Steam is fully exited, repeat with --apply.
```

Steam's local cloud-storage format is not a documented stable integration contract. The script expects the reviewed list-of-pairs structure; malformed or conflicting records are refused. It preserves unrelated entries and existing collection members. Steam itself remains responsible for any subsequent cloud synchronization. Restore the backup with Steam closed if needed.

## Optional Free Games Claimer

Polling is disabled by default. For a trusted compatible [Free Games Claimer](https://github.com/feldorn/free-games-claimer) deployment, set `FGC_URL` in your private environment to its HTTPS base URL and `FGC_POLL_SECONDS` if needed (default 86400, minimum 300).

The app reads only the documented successful-claims activity endpoint `GET /api/activity?limit=250`; verify your build supports it. TLS is verified, redirects refused and responses bounded. Claims are separate from verified owned games. Poll failures do not add titles. A checked non-PC exclusion is retired when a corresponding PC title is imported.
