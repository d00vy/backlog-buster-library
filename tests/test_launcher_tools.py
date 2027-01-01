"""Tests of optional launcher tooling, using only disposable fictional files."""
import contextlib
import io
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch

import apply_heroic_categories as heroic
import apply_steam_priority_collections as steam
import export_steam_library as steam_export


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = pathlib.Path(self.temp.name)

    def put(self, name, data):
        path = self.root / name
        path.write_text(json.dumps(data))
        return path

    def arguments(self, config, mapping, apply=False):
        return ["--config", str(config), "--mapping", str(mapping)] + (["--apply"] if apply else [])

    def test_heroic_dry_run_and_apply_preserve_existing(self):
        original = {"games": {"customCategories": {"Worth Trying": ["example-existing"], "Unrelated": ["example-other"]}}}
        config = self.put("heroic.json", original)
        raw = config.read_bytes()
        mapping = self.put("mapping.json", {"Worth Trying": ["example-existing", "example-new"]})
        with contextlib.redirect_stdout(io.StringIO()):
            heroic.main(self.arguments(config, mapping))
            self.assertEqual(config.read_bytes(), raw)
            self.assertEqual(list(self.root.glob("*.bak-*")), [])
            heroic.main(self.arguments(config, mapping, True))
        written = json.loads(config.read_text())
        self.assertEqual(written["games"]["customCategories"]["Worth Trying"], ["example-existing", "example-new"])
        self.assertEqual(written["games"]["customCategories"]["Unrelated"], ["example-other"])
        backups = list(self.root.glob("*.bak-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), raw)
        self.assertEqual(backups[0].stat().st_mode & 0o777, 0o600)

    def test_invalid_mapping_refuses_changes(self):
        config = self.put("heroic.json", {"games": {"customCategories": {}}})
        raw = config.read_bytes()
        mapping = self.put("bad.json", {"Worth Trying": [999999]})
        with self.assertRaises(ValueError):
            heroic.main(self.arguments(config, mapping, True))
        self.assertEqual(config.read_bytes(), raw)
        self.assertEqual(list(self.root.glob("*.bak-*")), [])

    def test_steam_dry_run_requires_closed_process_for_apply_and_merges(self):
        key = "user-collections.example"
        other = ["example.setting", {"value": "unchanged"}]
        value = {"id": "example", "name": "- Worth Trying", "added": [999998], "removed": [999997]}
        original = [[key, {"key": key, "value": json.dumps(value), "timestamp": 1, "example": "keep"}], other]
        config = self.put("steam.json", original)
        raw = config.read_bytes()
        mapping = self.put("mapping.json", {"- Worth Trying": [999997, 999999], "- Maybe Someday": [999996]})
        with contextlib.redirect_stdout(io.StringIO()):
            steam.main(self.arguments(config, mapping))
            self.assertEqual(config.read_bytes(), raw)
            with patch.object(steam, "steam_running", return_value=True):
                with self.assertRaises(RuntimeError):
                    steam.main(self.arguments(config, mapping, True))
            self.assertEqual(config.read_bytes(), raw)
            with patch.object(steam, "steam_running", return_value=False):
                steam.main(self.arguments(config, mapping, True))
        written = json.loads(config.read_text())
        self.assertEqual(written[1], other)
        self.assertEqual(written[0][0], key)
        self.assertEqual(written[0][1]["example"], "keep")
        value = json.loads(written[0][1]["value"])
        self.assertEqual(value["added"], [999997, 999998, 999999])
        self.assertEqual(value["removed"], [])
        self.assertEqual(json.loads(written[2][1]["value"])["name"], "- Maybe Someday")
        self.assertEqual(list(self.root.glob("*.bak-*"))[0].read_bytes(), raw)

    def test_unexpected_steam_format_fails_closed(self):
        config = self.put("steam.json", {"not": "the expected list"})
        original = config.read_bytes()
        mapping = self.put("mapping.json", {"- Maybe Someday": [999996]})
        with self.assertRaises(ValueError):
            steam.main(self.arguments(config, mapping, True))
        self.assertEqual(config.read_bytes(), original)
        self.assertEqual(list(self.root.glob("*.bak-*")), [])

    def test_steam_export_omits_identity_and_credentials(self):
        output = self.root / "private-export.json"
        response = {"response": {"steamid": "00000000000000000", "games":
                   [{"appid": 999999, "name": "Fictional Game", "playtime_forever": 61, "irrelevant": "ignored"}]}}
        with patch.dict("os.environ", {"STEAM_WEB_API_KEY": "fictional-key"}), \
                patch.object(steam_export, "fetch_owned_games", return_value=response) as fetch, \
                contextlib.redirect_stdout(io.StringIO()):
            steam_export.main(["--steamid", "00000000000000000", "--output", str(output)])
        fetch.assert_called_once_with("fictional-key", "00000000000000000")
        exported = output.read_text()
        self.assertEqual(json.loads(exported), {"game_count": 1, "games": [
            {"appid": 999999, "name": "Fictional Game", "playtime_forever_minutes": 61}]})
        self.assertNotIn("fictional-key", exported)
        self.assertNotIn("00000000000000000", exported)
        self.assertEqual(output.stat().st_mode & 0o777, 0o600)

    def test_steam_request_failure_does_not_print_url_or_write_file(self):
        output = self.root / "private-export.json"
        with patch.dict("os.environ", {"STEAM_WEB_API_KEY": "fictional-key"}), \
                patch.object(steam_export, "fetch_owned_games", side_effect=ValueError("url?key=fictional-key")):
            with self.assertRaises(SystemExit) as error:
                steam_export.main(["--steamid", "00000000000000000", "--output", str(output)])
        self.assertNotIn("fictional-key", str(error.exception))
        self.assertFalse(output.exists())
