#!/usr/bin/env python3
"""Export play-mode evidence from a local, already-populated Steam appinfo cache.

Supports the observed sharded appinfo format (magic 0x0756442A). No network
calls or dependencies; SteamID, raw metadata, and library titles are excluded.
The checked date records local extraction, not Valve's last compatibility test.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import struct
import sys
from datetime import datetime, timezone
from pathlib import Path

MAGIC = 0x0756442A
HEADER_SIZE = 44
RECORD_SIZE = 80
MAX_SHARD_BYTES = 64 * 1024 * 1024
MAX_DEPTH = 40
DECK = {1: "unsupported", 2: "playable", 3: "verified"}
CONTROLLER = {"full", "partial", "none"}
SOURCE = "Steam local appinfo cache"


def owned_appids(export: dict) -> set[int]:
    games = export.get("games") if isinstance(export, dict) else None
    if not isinstance(games, list):
        raise ValueError("Steam export must contain a games list")
    ids = set()
    for game in games:
        raw = game.get("appid") if isinstance(game, dict) else None
        if isinstance(raw, str) and re.fullmatch(r"[0-9]{1,10}", raw):
            raw = int(raw)
        if type(raw) is not int or not 0 < raw <= 0xFFFFFFFF:
            raise ValueError("Steam export contains an invalid appid")
        ids.add(raw)
    if not ids:
        raise ValueError("Steam export contains no app IDs")
    return ids


def parse_payload(payload: bytes, keys: list[bytes]) -> dict:
    """Read one indexed binary KeyValues object following its opaque digest."""
    def object_at(offset: int, depth: int = 0) -> tuple[dict, int]:
        if depth > MAX_DEPTH:
            raise ValueError("KV depth limit exceeded")
        result = {}
        while offset < len(payload):
            kind = payload[offset]
            offset += 1
            if kind == 8:
                return result, offset
            index = struct.unpack_from("<I", payload, offset)[0]
            offset += 4
            if index >= len(keys):
                raise ValueError("KV name index out of range")
            key = keys[index].decode("utf-8", errors="replace")
            if kind == 0:
                value, offset = object_at(offset, depth + 1)
            elif kind == 1:
                end = payload.index(b"\0", offset)
                value = payload[offset:end].decode("utf-8", errors="replace")
                offset = end + 1
            elif kind in (2, 3, 7):
                fmt = {2: "<i", 3: "<f", 7: "<Q"}[kind]
                value = struct.unpack_from(fmt, payload, offset)[0]
                offset += struct.calcsize(fmt)
            else:
                raise ValueError("Unsupported binary KV value type")
            result[key] = value
        raise ValueError("Unterminated binary KV object")

    root, end = object_at(20)
    if end != len(payload):
        raise ValueError("Unexpected bytes after binary KV object")
    app = root.get("appinfo")
    if not isinstance(app, dict):
        raise ValueError("Missing appinfo object")
    return app


def parse_shard(blob: bytes, ids: set[int]) -> tuple[dict[int, dict], int]:
    """Return matched records and malformed/mismatched record count."""
    if not HEADER_SIZE <= len(blob) <= MAX_SHARD_BYTES:
        raise ValueError("Invalid shard size")
    header = struct.unpack_from("<9I", blob)
    if header[0] != MAGIC:
        raise ValueError("Unsupported appinfo cache format")
    count, record_bytes, key_count, key_bytes, data_bytes = header[4:9]
    data_start = HEADER_SIZE + record_bytes + key_bytes
    if record_bytes != count * RECORD_SIZE or len(blob) != data_start + data_bytes:
        raise ValueError("Invalid shard section bounds")

    table = blob[HEADER_SIZE + record_bytes:data_start]
    keys = table.split(b"\0") if table else [b""]
    if keys[-1] != b"" or len(keys) - 1 != key_count:
        raise ValueError("Invalid shard key table")
    # Remove exactly the terminator; an empty key can be a real indexed key.
    keys = keys[:-1]

    records = {}
    bad = 0
    seen = set()
    for index in range(count):
        appid, begin, length = struct.unpack_from(
            "<3I", blob, HEADER_SIZE + index * RECORD_SIZE
        )
        if appid not in ids:
            continue
        if appid in seen:
            records.pop(appid, None)
            bad += 1
            continue
        seen.add(appid)
        if length < 21 or begin + length > data_bytes:
            bad += 1
            continue
        payload = blob[data_start + begin:data_start + begin + length]
        try:
            app = parse_payload(payload, keys)
            if type(app.get("appid")) is not int or app["appid"] != appid:
                raise ValueError("Record appid mismatch")
        except (ValueError, KeyError, TypeError, IndexError, struct.error):
            bad += 1
            continue
        common = app.get("common")
        if not isinstance(common, dict):
            common = {}
        deck = common.get("steam_deck_compatibility")
        category = deck.get("category") if isinstance(deck, dict) else None
        controller = common.get("controller_support")
        # Retain only the public compatibility facts needed by the app.
        records[appid] = {
            "deck": DECK.get(category, "unknown") if type(category) is int else "unknown",
            "controller": controller if isinstance(controller, str) and controller in CONTROLLER else "unknown",
        }
    return records, bad


def extract(appinfo_dir: Path, ids: set[int], checked: str) -> tuple[dict, int, int]:
    if not appinfo_dir.is_dir():
        raise ValueError("Appinfo shard directory does not exist")
    files = sorted(appinfo_dir.glob("appinfo_??.vdf"))
    if not files:
        raise ValueError("No sharded appinfo_??.vdf cache files found")
    evidence = {}
    conflicts = set()
    skipped_shards = bad_records = 0
    for path in files:
        try:
            if path.stat().st_size > MAX_SHARD_BYTES:
                raise ValueError("Shard length exceeds limit")
            # Cap the read even if Steam replaces the file during the scan.
            with path.open("rb") as handle:
                blob = handle.read(MAX_SHARD_BYTES + 1)
            records, bad = parse_shard(blob, ids)
        except (OSError, ValueError, struct.error):
            skipped_shards += 1
            continue
        bad_records += bad
        for appid, row in records.items():
            if appid in conflicts:
                continue
            if appid in evidence and row != evidence[appid]:
                evidence.pop(appid)
                conflicts.add(appid)
                bad_records += 1
                continue
            evidence[appid] = row
    # Absent or malformed records are omitted, rather than overwriting an
    # earlier evidence row. An existing record's absent fields are unknown.
    rows = [
        {
            "id": f"steam_{appid}",
            "play_evidence": {
                **evidence[appid],
                "source": SOURCE,
                "checked": checked,
            },
        }
        for appid in sorted(evidence)
    ]
    return {"schema": 1, "play_mode_evidence": rows}, skipped_shards, bad_records


def write_private(output: Path, document: dict) -> None:
    """Create, never overwrite, an owner-readable local file."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(output, flags, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(document, handle, indent=2)
        handle.write("\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steam-export", type=Path, required=True)
    parser.add_argument("--appinfo-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        with args.steam_export.open(encoding="utf-8") as handle:
            ids = owned_appids(json.load(handle))
        checked = datetime.now(timezone.utc).date().isoformat()
        document, skipped_shards, bad_records = extract(args.appinfo_dir, ids, checked)
        count = len(document["play_mode_evidence"])
        if not count:
            raise ValueError("No owned app IDs matched readable cache records")
        write_private(args.output, document)
    except (OSError, ValueError, struct.error) as exc:
        print(f"Export failed: {exc}", file=sys.stderr)
        return 1
    print(
        f"Exported evidence for {count}/{len(ids)} app IDs. "
        f"Skipped shards: {skipped_shards}; malformed/conflicting records: {bad_records}. "
        "Cached ratings are not a live compatibility or offline-launch test."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
