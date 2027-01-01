"""Synthetic tests for the offline Steam compatibility exporter."""
import io
import json
import struct
import unittest
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from scripts import export_steam_play_modes as exporter


def synthetic_shard(apps):
    """Encode synthetic app IDs only, using the observed indexed KV format."""
    keys = []
    payloads = []

    def indexed(key):
        if key not in keys:
            keys.append(key)
        return struct.pack("<I", keys.index(key))

    def obj(mapping):
        parts = []
        for key, value in mapping.items():
            if isinstance(value, dict):
                kind, encoded = 0, obj(value)
            elif isinstance(value, str):
                kind, encoded = 1, value.encode("utf-8") + b"\0"
            else:
                kind, encoded = 2, struct.pack("<i", value)
            parts.append(bytes([kind]) + indexed(key) + encoded)
        return b"".join(parts) + b"\x08"

    for record_id, app in apps:
        payloads.append((record_id, bytes(20) + obj({"appinfo": app})))

    table = b"".join(key.encode("utf-8") + b"\0" for key in keys)
    metadata = []
    offset = 0
    for appid, payload in payloads:
        metadata.append(struct.pack("<3I", appid, offset, len(payload)) + bytes(68))
        offset += len(payload)
    header = struct.pack(
        "<9I", exporter.MAGIC, 1, 0, 256, len(apps), len(apps) * 80,
        len(keys), len(table), offset
    ) + bytes(8)
    return header + b"".join(metadata) + table + b"".join(p for _, p in payloads)


def app(appid, controller=None, category=None, extra=None):
    common = dict(extra or {})
    if controller is not None:
        common["controller_support"] = controller
    if category is not None:
        common["steam_deck_compatibility"] = {"category": category}
    return {"appid": appid, "common": common}


class SteamPlayModesTests(unittest.TestCase):
    def test_owned_ids_ignore_titles_and_steamid(self):
        export = {
            "steamid": "synthetic-private-id",
            "games": [{"appid": 90000001, "name": "Synthetic"},
                      {"appid": "90000002"}, {"appid": 90000001}],
        }
        self.assertEqual(exporter.owned_appids(export), {90000001, 90000002})
        for bad in ({}, {"games": []}, {"games": [{"appid": True}]},
                    {"games": [{"appid": -1}]}):
            with self.assertRaises(ValueError):
                exporter.owned_appids(bad)

    def test_categories_controller_and_owned_filter(self):
        blob = synthetic_shard([
            (90000001, app(90000001, "full", 3)),
            (90000002, app(90000002, "partial", 2)),
            (90000003, app(90000003, "none", 1)),
            (90000004, app(90000004)),
            (90000005, app(90000005, "impossible", 9)),
            (90000006, app(90000006, "full", 3)),
        ])
        found, bad = exporter.parse_shard(blob, set(range(90000001, 90000006)))
        self.assertEqual(bad, 0)
        self.assertEqual(found, {
            90000001: {"deck": "verified", "controller": "full"},
            90000002: {"deck": "playable", "controller": "partial"},
            90000003: {"deck": "unsupported", "controller": "none"},
            90000004: {"deck": "unknown", "controller": "unknown"},
            90000005: {"deck": "unknown", "controller": "unknown"},
        })

    def test_empty_key_and_no_unrelated_metadata(self):
        blob = synthetic_shard([(90000001, app(90000001, "full", 3, {
            "": {"unrelated": "synthetic secret"}, "name": "not exported"
        }))])
        self.assertEqual(exporter.parse_shard(blob, {90000001}), ({
            90000001: {"deck": "verified", "controller": "full"}
        }, 0))

    def test_malformed_header_and_record_appid_mismatch(self):
        blob = synthetic_shard([(90000001, app(90000002, "full", 3))])
        found, bad = exporter.parse_shard(blob, {90000001})
        self.assertEqual((found, bad), ({}, 1))
        for corrupt in (blob[:-1], bytes(4) + blob[4:]):
            with self.assertRaises(ValueError):
                exporter.parse_shard(corrupt, {90000001})

    def test_malformed_payload_isolated(self):
        blob = bytearray(synthetic_shard([
            (90000001, app(90000001, "full", 3)),
            (90000002, app(90000002, "partial", 2)),
        ]))
        header = struct.unpack_from("<9I", blob)
        data_start = 44 + header[5] + header[7]
        blob[data_start + 20] = 0x99
        found, bad = exporter.parse_shard(bytes(blob), {90000001, 90000002})
        self.assertEqual(bad, 1)
        self.assertEqual(found, {90000002: {
            "deck": "playable", "controller": "partial"
        }})

    def test_extract_sanitizes_and_omits_unmatched(self):
        root = MagicMock()
        root.is_dir.return_value = True
        path = MagicMock()
        path.stat.return_value.st_size = 500
        path.open.return_value = io.BytesIO(synthetic_shard([
            (90000001, app(90000001, "full", 3, {"name": "private-title"}))
        ]))
        root.glob.return_value = [path]
        result, skipped, bad = exporter.extract(root, {90000001, 90000002}, "2000-01-01")
        self.assertEqual((skipped, bad), (0, 0))
        self.assertEqual(result, {
            "schema": 1,
            "play_mode_evidence": [{
                "id": "steam_90000001",
                "play_evidence": {
                    "deck": "verified",
                    "controller": "full",
                    "source": "Steam local appinfo cache",
                    "checked": "2000-01-01",
                },
            }],
        })
        self.assertNotIn("private-title", json.dumps(result))

    def test_output_is_exclusive_owner_only(self):
        with patch.object(exporter.os, "open") as open_mock:
            open_mock.side_effect = FileExistsError
            with self.assertRaises(FileExistsError):
                exporter.write_private(Path("already-exists.json"), {})
            _, flags, mode = open_mock.call_args.args
            self.assertTrue(flags & exporter.os.O_EXCL)
            self.assertTrue(flags & exporter.os.O_CREAT)
            self.assertEqual(mode, 0o600)

    def test_disk_roundtrip(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "appinfo_00.vdf").write_bytes(synthetic_shard([
                (90000001, app(90000001, "full", 3))
            ]))
            owned = root / "owned.json"
            owned.write_text(json.dumps({"games": [{"appid": 90000001}]}))
            output = root / "output.json"
            args = ["--steam-export", str(owned), "--appinfo-dir", str(root), "--output", str(output)]
            self.assertEqual(exporter.main(args), 0)
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)
            raw = output.read_bytes()
            self.assertEqual(json.loads(raw)["play_mode_evidence"][0]["play_evidence"]["deck"], "verified")
            self.assertEqual(exporter.main(args), 1)
            self.assertEqual(output.read_bytes(), raw)

    def test_duplicate_records_fail_closed(self):
        blob = synthetic_shard([
            (90000001, app(90000002, "full", 3)),
            (90000001, app(90000001, "full", 3)),
        ])
        self.assertEqual(exporter.parse_shard(blob, {90000001}), ({}, 2))


if __name__ == "__main__":
    unittest.main()
