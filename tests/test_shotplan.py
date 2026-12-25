import unittest

from video import build, motion, shotplan


class ShotPlan(unittest.TestCase):
    def setUp(self):
        self.engine, self.cats = build.load()
        self.presets = motion.presets()

    def test_every_category_and_length_gives_a_complete_plan(self):
        for c in self.cats:
            for n in range(1, 9):
                p = shotplan.plan(c["no"], "컵", shots=n, seconds=5)
                shots = p["shots"]
                self.assertEqual([s["no"] for s in shots], list(range(1, n + 1)))
                self.assertEqual([s["start"] for s in shots], [i * 5 for i in range(n)])
                self.assertEqual(shots[0]["transition"], "open")
                if n > 1:
                    self.assertEqual((shots[0]["size"], shots[-1]["size"]), ("close", "wide"))
                for a, b in zip(shots, shots[1:]):
                    self.assertNotEqual(a["camera"], b["camera"], f"{c['name']} {n}")
                for s in shots:
                    self.assertIn(s["camera"], self.presets)
                    self.assertIn(self.engine["people"], s["prompt"])
                    self.assertIn(f"시드 {p['anchors']['seed']}", s["prompt"])
                    self.assertIn(self.presets[s["camera"]]["prompt"], s["prompt"])
                self.assertIn(self.engine["people"], p["multishot"])
                self.assertEqual(p["multishot"].count("Shot "), n)

    def test_transitions_follow_shot_size_jumps(self):
        shots = shotplan.plan(5, shots=4)["shots"]
        self.assertEqual([s["size"] for s in shots], ["close", "medium", "close", "wide"])
        self.assertEqual([s["transition"] for s in shots], ["open", "continuous", "continuous", "cut"])
        self.assertIn("새 각도", shots[3]["prompt"])
        self.assertIn("앞 컷의 마지막 장면", shots[1]["prompt"])

    def test_category_camera_words_choose_presets(self):
        self.assertEqual(shotplan.plan(1, shots=4)["shots"][0]["camera"], "tilt_up")  # 틸트업
        cams = [s["camera"] for s in shotplan.plan(2, shots=4)["shots"]]  # 짐벌 팔로우샷 → 드론처럼 상승
        self.assertEqual(cams[:2], ["tracking", "crane_up"])

    def test_anchors_seed_and_fixed_motion(self):
        a = shotplan.plan(5, "무선 청소기")
        self.assertEqual(a["anchors"]["seed"], shotplan.plan(5, "무선 청소기")["anchors"]["seed"])
        self.assertNotEqual(a["anchors"]["seed"], shotplan.plan(5, "다른 주제")["anchors"]["seed"])
        self.assertIn("무선 청소기", a["anchors"]["product"])
        self.assertEqual(shotplan.plan(5, seed=7)["anchors"]["seed"], 7)
        self.assertEqual({s["camera"] for s in shotplan.plan(5, motion_id="handheld")["shots"]}, {"handheld"})
        with self.assertRaises(ValueError):
            shotplan.plan(5, motion_id="nope")
        with self.assertRaises(ValueError):
            shotplan.plan(33)

    def test_more_shots_add_detail_cutaways_and_keep_the_last_beat(self):
        c = next(c for c in self.cats if c["no"] == 5)
        beats = shotplan.beats(c, 6)
        self.assertEqual((beats[0], beats[-1]), (c["scene"], c["flow"][-1]))
        self.assertTrue(any(b.startswith("디테일 컷") for b in beats))


if __name__ == "__main__":
    unittest.main()
