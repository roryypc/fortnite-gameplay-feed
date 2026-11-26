import unittest
from xml.etree import ElementTree as ET

from scripts.build_feed import (
    _collection, _unwrap, diff_maps, filter_br_weapons,
    filter_lootpool_weapons, make_feed, records_by_id, record_name,
)


class ApiParserTests(unittest.TestCase):
    def test_unwrap_fn_api_envelope(self):
        self.assertEqual(_unwrap({"status": 200, "data": {"cleanBuild": "43.11"}}), {"cleanBuild": "43.11"})

    def test_extract_list_and_total(self):
        rows, total = _collection({"items": [{"id": "a"}, {"id": "b"}], "total": 2})
        self.assertEqual(len(rows), 2)
        self.assertEqual(total, 2)

    def test_filter_athena_records(self):
        rows = [
            {"id": f"WID_Assault_Athena_{i}", "name": f"Rifle {i}", "stats": {"damage": 30}}
            for i in range(12)
        ] + [{"id": "WID_CreativeOnly", "name": "Creative gun"}]
        filtered = filter_br_weapons(rows)
        self.assertEqual(len(filtered), 12)

    def test_lootpool_matches_weapon_ids(self):
        rows = [
            {"itemId": "WID_Assault_Athena_1", "name": "Rifle", "chance": 0.2},
            {"itemId": "WID_Heal_Athena_1", "name": "Healing", "chance": 0.1},
        ]
        self.assertEqual(len(filter_lootpool_weapons(rows, {"WID_Assault_Athena_1"})), 1)

    def test_lootpool_snapshot_diff_detects_changes(self):
        before = {
            "Rifle|poolId=br-solo": {"itemId": "Rifle", "weight": 1},
            "Shotgun|poolId=br-solo": {"itemId": "Shotgun", "weight": 1},
        }
        after = {
            "Rifle|poolId=br-solo": {"itemId": "Rifle", "weight": 0},
            "SMG|poolId=br-solo": {"itemId": "SMG", "weight": 1},
        }
        diff = diff_maps(before, after)
        self.assertEqual(diff["added"], ["SMG|poolId=br-solo"])
        self.assertEqual(diff["removed"], ["Shotgun|poolId=br-solo"])
        self.assertEqual(diff["changed"], ["Rifle|poolId=br-solo"])

    def test_records_and_diff(self):
        old = records_by_id([
            {"id": "w1", "name": "Rifle", "stats": {"damage": 30}},
            {"id": "w2", "name": "Shotgun"},
        ])
        new = records_by_id([
            {"id": "w1", "name": "Rifle", "stats": {"damage": 32}},
            {"id": "w3", "name": "SMG"},
        ])
        diff = diff_maps(old, new)
        self.assertEqual(diff["added"], ["w3"])
        self.assertEqual(diff["removed"], ["w2"])
        self.assertEqual(diff["changed"], ["w1"])

    def test_feed_is_valid_rss_xml(self):
        item = {
            "guid": "test-guid",
            "title": "Fortnite v43.12 — 1 weapon stat change",
            "link": "https://fn-api.cc/docs",
            "published": "2026-11-26T12:00:00Z",
            "description": "Test gameplay update",
        }
        root = ET.fromstring(make_feed([item]))
        self.assertEqual(root.tag, "rss")
        self.assertEqual(root.findtext("./channel/item/title"), item["title"])
        self.assertEqual(root.findtext("./channel/item/category"), "Battle Royale Gameplay")


if __name__ == "__main__":
    unittest.main()
