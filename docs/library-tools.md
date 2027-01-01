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

## Play mode evidence

The library and recommendation filters independently support **Handheld**, **Desktop**, **Couch / streamed**, and review queues for unknown suitability. Any play mode retains the existing unfiltered behavior. Play modes are not exclusive; they do not affect priority, completion status or recommendation rotation rules.

- Handheld: Steam Deck Verified (which covers Deck input even if a generic store listing says partial), or Playable with recorded full controller support. Playable can need extra setup; Deck ratings only apply to the specific Steam version. Other stores need a manual suitability choice based on testing. Unsupported or explicitly no controller support excludes handheld automatically.
- Desktop: recorded full keyboard/mouse support, or manual Yes. This does not certify hardware requirements. Unknown is not assumed to mean desktop.
- Couch: recorded full controller support (or Deck Verified without contradictory input evidence). This is a recommendation for controller-friendly play, not a guarantee of Moonlight streaming compatibility, controller mapping or legibility.

Use **Auto**, **Yes** or **No** independently per storefront in the card's mode details. Manual Yes/No overrides automatic evidence. The filter matches the same storefront copy when combined with an ownership filter. Without a store filter, any matching copy makes the grouped title eligible; unknown review lists only groups without a matching Yes and with at least one unknown copy. Evidence never carries across versions.

Import an exact-ID evidence file using **Import catalog / backup / mode evidence** (obtain IDs from your private exported catalog):

```json
{
  "schema": 1,
  "play_mode_evidence": [
    {
      "id": "demo-1",
      "play_evidence": {
        "deck": "verified",
        "controller": "full",
        "keyboard": "full",
        "source": "Fictional example only",
        "checked": "2027-01-01"
      }
    },
    {
      "id": "demo-3",
      "play_evidence": {
        "controller": "none",
        "keyboard": "full",
        "source": "Fictional example only",
        "checked": "2027-01-01"
      }
    },
    {
      "id": "demo-4",
      "play_evidence": {
        "deck": "playable",
        "controller": "full",
        "source": "Fictional example only",
        "checked": "2027-01-01"
      }
    }
  ]
}
````

The [synthetic evidence file](../examples/play-mode-evidence.synthetic.json) is for use with the fictional catalog only. Each record requires a unique store ID, a source description (max 300 characters) and checked date (YYYY-MM-DD). Include at least one of `deck` (Steam only: verified/playable/unsupported/unknown), `controller` (full/partial/none/unknown), or `keyboard` (full/none/unknown). Evidence is replaced per explicitly included ID; omission leaves other records untouched. Malformed matched rows or duplicate IDs reject the entire import. Unmatched IDs (such as hidden Steam titles) are skipped and counted; an entirely unmatched import is rejected. Review the specific store listing or [Valve's Deck compatibility criteria](https://www.steamdeck.com/en/verified); no remote lookup or cross-store inference is performed. Keep your real files private. Normal launcher refreshes retain existing evidence and manual choices when those fields are omitted. Backups include both fields; older schema-1 files still import normally.

For travel, verify actual offline launch with network disconnected, installation, controls and saves on the target device. A Deck rating does not imply offline availability or cloud-save support. This tool does not launch games, test hardware, sync saves, or change launchers. The server requires connectivity; downloading a backup is separate from any offline game preparation.

### Optional local Steam evidence exporter

For Steam installations using the observed sharded appinfo cache format, generate a private evidence file without an API call or API key:

```sh
python3 scripts/export_steam_play_modes.py \
  --steam-export /path/to/steam_library.json \
  --appinfo-dir ~/.steam/steam/appcache/appinfo \
  --output my-play-mode-evidence.json
```

Use the same owned-games export that you used to build the catalog. Import the resulting file after the catalog is present. It reads only the explicit local directory and only exports matching owned app IDs plus Deck/controller fields. Absent, unreadable, conflicting, or unsupported-format records are omitted. Missing fields in a readable record are marked unknown; evidence reflects the cache at extraction, not a live compatibility check. Steam's binary format is undocumented and may change. Keyboard/mouse evidence is not inferred from missing controller flags or even an explicit no-controller listing (other inputs, including VR, may be required). Use a manual Desktop Yes or imported keyboard/mouse support to populate that mode; the Steam cache alone does not provide universal desktop suitability. Keep the output private; the exporter refuses to overwrite an existing file. No appinfo blobs, account identifiers or credentials are included.
