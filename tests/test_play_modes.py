"""Compatibility fields remain optional, validated and preserved across sync."""
import unittest
from app import valid
from sync_catalog import merge_catalog


def game(id="fictional", store="Steam"):
    return {"id": id, "title": "Fictional title", "store": store,
            "tags": [], "history": False, "priority": "Worth Trying"}


def state(g):
    return {"schema": 1, "catalog": {"schema": 1, "games": [g]}, "progress": {}}


class PlayModesTest(unittest.TestCase):
    def setUp(self):
        self.evidence = {"deck": "verified", "controller": "full", "keyboard": "full",
                         "source": "Fictional test", "checked": "2027-01-01"}
        self.modes = {"handheld": True, "desktop": False, "couch": True}

    def test_legacy_and_modes_valid(self):
        self.assertTrue(valid(state(game())))
        self.assertTrue(valid(state({**game(), "play_evidence": self.evidence, "play_modes": self.modes})))
        self.assertTrue(valid(state({**game(), "play_modes": {}})))

    def test_invalid_evidence_and_overrides(self):
        for changed in [{"deck": "perfect"}, {"controller": True}, {"keyboard": "partial"},
                        {"source": ""}, {"checked": "yesterday"}, {"extra": "unrecognized"}]:
            with self.subTest(changed=changed):
                self.assertFalse(valid(state({**game(), "play_evidence": {**self.evidence, **changed}})))
        self.assertFalse(valid(state({**game(store="Epic"), "play_evidence": self.evidence})))
        for modes in [{"handheld": "yes"}, {"mobile": True}, {"desktop": 1}, None]:
            self.assertFalse(valid(state({**game(), "play_modes": modes})))

    def test_launcher_sync_preserves_fields(self):
        old = {"schema": 1, "games": [{**game(), "play_evidence": self.evidence, "play_modes": self.modes}]}
        new = {"schema": 1, "games": [{**game(), "priority": "Unranked", "tags": ["Adventure"]}]}
        merged, added = merge_catalog(old, new)
        self.assertEqual(added, 0)
        updated = merged["games"][0]
        self.assertEqual(updated["priority"], "Worth Trying")
        self.assertEqual(updated["tags"], ["Adventure"])
        self.assertEqual(updated["play_evidence"], self.evidence)
        self.assertEqual(updated["play_modes"], self.modes)
        self.assertNotIn("play_evidence", new["games"][0])
