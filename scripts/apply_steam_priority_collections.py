#!/usr/bin/env python3
"""Merge reviewed Steam collection assignments into an explicitly chosen local file."""
import argparse
import datetime as dt
import hashlib
import json
import subprocess
from pathlib import Path

from launcher_tools import load_json, load_mapping, print_counts, save_with_backup


def valid_appid(value):
    return (type(value) is int and 0 < value < 2**32) or (
        isinstance(value, str) and value.isascii() and value.isdecimal()
        and len(value) <= 10 and 0 < int(value) < 2**32
    )


def steam_running():
    # Refuse writes if Steam cannot be checked; dry runs need no process lookup.
    for process in ("steam", "steamwebhelper"):
        result = subprocess.run(["pgrep", "-x", process], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if result.returncode == 0:
            return True
        if result.returncode != 1:
            raise RuntimeError("Could not check Steam's process state.")
    return False


def collection_key(name):
    return "backlog-buster-" + hashlib.sha256(name.casefold().encode()).hexdigest()[:24]


def merged_collections(cloud, mapping, timestamp):
    """Adapt the historical list-of-pairs writer, preserving other entries."""
    if not isinstance(cloud, list):
        raise ValueError("Unexpected Steam cloud-storage JSON format.")

    index = {}
    keys = set()
    for i, entry in enumerate(cloud):
        if not (isinstance(entry, list) and len(entry) == 2 and isinstance(entry[0], str)):
            raise ValueError("Unexpected Steam cloud-storage entry.")
        key, meta = entry
        if key in keys:
            raise ValueError("Duplicate Steam cloud-storage key.")
        keys.add(key)
        if not key.startswith("user-collections."):
            continue
        if not isinstance(meta, dict):
            raise ValueError("Unexpected Steam collection metadata.")
        if meta.get("is_deleted"):
            continue
        raw = meta.get("value")
        if not isinstance(raw, str):
            raise ValueError("Unexpected Steam collection value.")
        value = json.loads(raw)
        if not isinstance(value, dict) or not isinstance(value.get("name"), str):
            raise ValueError("Unexpected Steam collection value.")
        category = value["name"].casefold()
        if category in index:
            raise ValueError("Duplicate Steam collection display name.")
        index[category] = (i, key, meta, value)

    changes = {}
    updated = list(cloud)
    for name, appids in mapping.items():
        explicit = {int(x) for x in appids}
        current = index.get(name.casefold())
        if current:
            idx, key, old_meta, value = current
            if not all(isinstance(value.get(n, []), list) and all(valid_appid(x) for x in value.get(n, []))
                       for n in ("added", "removed")):
                raise ValueError("Unexpected Steam collection assignment format.")
            previous = {int(x) for x in value.get("added", [])}
            removed = {int(x) for x in value.get("removed", [])} - explicit
            meta = dict(old_meta)
            value = dict(value)
        else:
            idx = None
            ident = collection_key(name)
            key = "user-collections." + ident
            if key in keys:
                raise ValueError("Managed Steam collection key already exists; refusing replacement.")
            keys.add(key)
            previous, removed = set(), set()
            meta = {"conflictResolutionMethod": "custom", "strMethodId": "union-collections"}
            value = {"id": ident, "name": name}

        merged = previous | explicit
        value.update({"added": sorted(merged), "removed": sorted(removed)})
        meta.update({"key": key, "timestamp": timestamp, "version": str(timestamp),
                     "value": json.dumps(value, separators=(",", ":"))})
        if idx is None:
            updated.append([key, meta])
        else:
            updated[idx] = [key, meta]
        changes[name] = (len(previous), len(merged))
    return updated, changes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path, help="Explicit Steam cloud-storage namespace file.")
    parser.add_argument("--mapping", required=True, type=Path, help="Reviewed collection-to-app-ID JSON object.")
    parser.add_argument("--apply", action="store_true", help="Back up and write; fully exit Steam first.")
    args = parser.parse_args(argv)
    path, original, cloud = load_json(args.config)
    mapping = load_mapping(args.mapping, valid_appid)
    if len({name.casefold() for name in mapping}) != len(mapping):
        raise ValueError("Mapping has duplicate collection names.")
    updated, changes = merged_collections(cloud, mapping, int(dt.datetime.now().timestamp()))
    print_counts(changes)
    if not args.apply:
        print("DRY RUN ONLY. No files were changed. Fully exit Steam before applying.")
        return
    if steam_running():
        raise RuntimeError("Steam appears to be running. Fully exit Steam before applying.")
    backup = save_with_backup(path, original, updated)
    print(f"Applied. Backup: {backup.name}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, RuntimeError) as error:
        raise SystemExit(str(error))
