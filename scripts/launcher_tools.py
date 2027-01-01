"""Shared safeguards for opt-in, local launcher configuration writers."""
import datetime as dt
import json
import os
import stat
import tempfile
from pathlib import Path


def load_json(path):
    path = Path(path).expanduser().resolve(strict=True)
    original = path.read_bytes()
    return path, original, json.loads(original)


def load_mapping(path, validator):
    _, _, mapping = load_json(path)
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("Mapping must be a nonempty JSON object.")
    for category, entries in mapping.items():
        if not isinstance(category, str) or not category.strip():
            raise ValueError("Category names must be nonempty strings.")
        if not isinstance(entries, list) or not all(validator(entry) for entry in entries):
            raise ValueError(f"Invalid assignment list for {category!r}.")
    return mapping


def print_counts(changes):
    for name, (before, after) in changes.items():
        print(f"{name}: {before} -> {after}")
    print()


def save_with_backup(path, original, updated):
    """Private backup + same-directory atomic replacement of the checked file."""
    if path.read_bytes() != original:
        raise RuntimeError("Config changed since it was read; repeat the dry run.")
    mode = stat.S_IMODE(path.stat().st_mode)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    backup = path.with_name(f"{path.name}.bak-{stamp}")
    with os.fdopen(os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as fp:
        fp.write(original)
        fp.flush()
        os.fsync(fp.fileno())
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".tmp-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            os.fchmod(fp.fileno(), mode)
            json.dump(updated, fp, ensure_ascii=False, indent=2)
            fp.write("\n")
            fp.flush()
            os.fsync(fp.fileno())
        json.loads(Path(temp_name).read_bytes())
        if path.read_bytes() != original:
            raise RuntimeError("Config changed during backup; no replacement made.")
        os.replace(temp_name, path)
    finally:
        Path(temp_name).unlink(missing_ok=True)
    return backup
