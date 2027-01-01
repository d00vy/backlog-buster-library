#!/usr/bin/env python3
"""Export owned Steam games; adapted from the original read-only API exporter."""
import argparse
import getpass
import json
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path


API_URL = "https://api.steampowered.com/IPlayerService/GetOwnedGames/v0001/"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch_owned_games(api_key, steamid):
    params = urllib.parse.urlencode({
        "key": api_key, "steamid": steamid, "include_appinfo": "true",
        "include_played_free_games": "true", "format": "json",
    })
    request = urllib.request.Request(API_URL + "?" + params,
        headers={"User-Agent": "Backlog-Buster-Library-Exporter/1.0"})
    with urllib.request.build_opener(NoRedirect).open(request, timeout=30) as response:
        body = response.read(15_000_001)
    if len(body) > 15_000_000:
        raise ValueError("Steam reply exceeds the export limit.")
    return json.loads(body)


def clean_owned_games(raw):
    games = raw.get("response", {}).get("games")
    if not isinstance(games, list):
        raise ValueError("Steam returned no owned-games list. Check the API key and account visibility.")
    cleaned = []
    for g in games:
        if not isinstance(g, dict) or type(g.get("appid")) is not int or not isinstance(g.get("name"), str):
            raise ValueError("Steam reply contains unexpected game fields.")
        playtime = g.get("playtime_forever", 0)
        if type(playtime) is not int or playtime < 0:
            raise ValueError("Steam reply contains unexpected playtime.")
        cleaned.append({"appid": g["appid"], "name": g["name"], "playtime_forever_minutes": playtime})
    return {"game_count": len(cleaned), "games": sorted(cleaned, key=lambda x: x["name"].casefold())}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steamid", required=True, help="Explicit SteamID64 of an account you may query.")
    parser.add_argument("--output", required=True, type=Path, help="New private owned-games export.")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[0-9]{17}", args.steamid):
        raise SystemExit("Supply a 17-digit SteamID64.")
    if args.output.expanduser().exists():
        raise SystemExit("Output already exists; choose a new private filename.")
    api_key = os.environ.get("STEAM_WEB_API_KEY") or getpass.getpass("Steam Web API key (not saved): ").strip()
    if not api_key:
        raise SystemExit("No Steam Web API key supplied.")
    try:
        output = clean_owned_games(fetch_owned_games(api_key, args.steamid))
    except Exception:
        # Exceptions from URL handling can include the query string. Never print
        # the request URL, account, key, or raw response.
        raise SystemExit("Steam export failed. Check account visibility and API access.") from None
    path = args.output.expanduser()
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as fp:
        json.dump(output, fp, ensure_ascii=False, indent=2)
        fp.write("\n")
    print(f"Exported {output['game_count']} games; no API key or SteamID stored.")


if __name__ == "__main__":
    main()
