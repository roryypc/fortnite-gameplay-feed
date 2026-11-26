import unittest
from scripts.build_feed import parse_index, parse_detail, has_gameplay_impact, fingerprint, make_feed

INDEX = '''
<html><body><table>
<tr><th>Version</th><th>First seen</th><th>Weapons added</th><th>Vaulted</th><th>Stat changes</th><th>Hotfix days</th><th>New cosmetics</th></tr>
<tr><td><a href="/patch-notes/43-10/">v43.10</a></td><td>2026-11-13</td><td>17</td><td>5</td><td>0</td><td>3</td><td>63</td></tr>
<tr><td><a href="/patch-notes/43-11/">v43.11</a></td><td>2026-11-25</td><td>0</td><td>0</td><td>0</td><td>0</td><td>22</td></tr>
</table></body></html>
'''

DETAIL = '''
<html><body>
<h1>Fortnite v43.10 Patch Notes</h1>
<p>Update v43.10 first appeared in the game files on 2026-11-13.</p>
<h2>Weapons added (2)</h2><ul><li>Flapjack Rifle (Common, Rare)</li><li>Frenzy Auto Shotgun (Rare)</li></ul>
<h2>Weapons vaulted (1)</h2><ul><li>Auto Shotgun (Legendary)</li></ul>
<table><tr><th>Weapon</th><th>Rarity</th><th>Stat</th><th>Before</th><th>After</th></tr>
<tr><td>Test Rifle</td><td>Rare</td><td>Damage</td><td>30</td><td>32</td></tr></table>
</body></html>
'''

class ParserTests(unittest.TestCase):
    def test_index_parses_versions_and_counts(self):
        rows = parse_index(INDEX, "https://fndb.gg/patch-notes/")
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["slug"], "43-10")
        self.assertEqual(rows[0]["added"], 17)
        self.assertEqual(rows[0]["hotfix_days"], 3)

    def test_cosmetic_only_version_is_ignored(self):
        rows = parse_index(INDEX)
        self.assertTrue(has_gameplay_impact(rows[0]))
        self.assertFalse(has_gameplay_impact(rows[1]))

    def test_detail_extracts_weapon_lists_and_stat_changes(self):
        detail = parse_detail(DETAIL)
        self.assertIn("Flapjack Rifle (Common, Rare)", detail["added_names"])
        self.assertIn("Auto Shotgun (Legendary)", detail["vaulted_names"])
        self.assertIn("Test Rifle (Rare): Damage 30 → 32", detail["stat_rows"])

    def test_fingerprint_changes_when_gameplay_data_changes(self):
        rows = parse_index(INDEX)
        detail = parse_detail(DETAIL)
        first = fingerprint(rows[0], detail)
        rows[0]["vaulted"] += 1
        second = fingerprint(rows[0], detail)
        self.assertNotEqual(first, second)

    def test_feed_is_valid_rss_xml(self):
        sample = [{
            "guid": "test-guid", "title": "Fortnite v43.10 — gameplay update",
            "link": "https://fndb.gg/patch-notes/43-10/", "published": "2026-11-13T00:00:00Z",
            "description": "Weapons added: Flapjack Rifle", "version": "v43.10"
        }]
        from xml.etree import ElementTree as ET
        root = ET.fromstring(make_feed(sample))
        self.assertEqual(root.tag, "rss")
        self.assertEqual(root.findtext("./channel/item/title"), sample[0]["title"])

if __name__ == "__main__":
    unittest.main()
