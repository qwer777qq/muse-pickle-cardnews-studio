import unittest

from video import build, reverse


class VideoPrompts(unittest.TestCase):
    def setUp(self):
        self.engine, self.cats = build.load()

    def test_all_32_fit_the_length_limit(self):
        self.assertEqual([c["no"] for c in self.cats], list(range(1, 33)))
        for c in self.cats:
            self.assertEqual(len(build.shots(c)), 4, c["name"])
            self.assertLessEqual(len(build.prompt(c, self.engine)), self.engine["max_chars"], c["name"])

    def test_people_rule_is_in_every_prompt(self):
        for c in self.cats:
            text = build.prompt(c, self.engine)
            self.assertIn(self.engine["people"], text)
            self.assertEqual(len(build.clips(c, self.engine)), 4)
            self.assertTrue(all(self.engine["people"] in t for t in build.clips(c, self.engine)))
            self.assertEqual(self.engine["photo_news"] in text, c["photo_news"])

    def test_references_have_100k_views(self):
        for c in self.cats:
            self.assertTrue(c["refs"], c["name"])
            self.assertTrue(all(r["views"] >= 100_000 for r in c["refs"]))

    def test_committed_files_are_current(self):
        for path, text in build.build().items():
            self.assertEqual(path.read_text(encoding="utf-8"), text, path.name)

    def test_flash_cuts_are_joined(self):
        shots = reverse.to_shots([2.0, 2.1, 5.0, 9.9], 10.0)
        self.assertEqual([(s["start"], s["end"]) for s in shots], [(0, 2.0), (2.0, 5.0), (5.0, 10.0)])


if __name__ == "__main__":
    unittest.main()
