#!/usr/bin/env python3
"""Merge reviewed Heroic category assignments. Adapted from the original tool."""
import argparse
from pathlib import Path

from launcher_tools import load_json, load_mapping, print_counts, save_with_backup


def merged_config(config, mapping):
    if not isinstance(config, dict):
        raise ValueError("Unexpected Heroic config format.")
    games = config.setdefault("games", {})
    if not isinstance(games, dict):
        raise ValueError("Heroic games config is not an object.")
    custom = games.setdefault("customCategories", {})
    if not isinstance(custom, dict):
        raise ValueError("Heroic customCategories is not an object.")

    changes = {}
    for category, game_ids in mapping.items():
        existing = custom.get(category, [])
        if not isinstance(existing, list) or not all(isinstance(x, str) for x in existing):
            raise ValueError(f"Category {category!r} has an unexpected format.")
        merged = list(dict.fromkeys(existing + game_ids))
        custom[category] = merged
        changes[category] = (len(existing), len(merged))
    return config, changes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path, help="Explicit Heroic store JSON config.")
    parser.add_argument("--mapping", required=True, type=Path, help="Reviewed category-to-game-ID JSON object.")
    parser.add_argument("--apply", action="store_true", help="Back up and write; fully exit Heroic first.")
    args = parser.parse_args(argv)
    path, original, config = load_json(args.config)
    mapping = load_mapping(args.mapping, lambda x: isinstance(x, str) and bool(x.strip()))
    updated, changes = merged_config(config, mapping)
    print_counts(changes)
    if not args.apply:
        print("DRY RUN ONLY. No files were changed. Fully exit Heroic before applying.")
        return
    backup = save_with_backup(path, original, updated)
    print(f"Applied. Backup: {backup.name}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, RuntimeError) as error:
        raise SystemExit(str(error))
