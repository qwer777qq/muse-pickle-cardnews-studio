import json
import tempfile
import unittest
from pathlib import Path

from video import build, longform
from video.reverse import probe, run


class Plan(unittest.TestCase):
    def test_blocks_fit_the_app_and_cover_the_length(self):
        for name, m in longform.profiles().items():
            for minutes in (0.5, 1, 3, 7.5, 10):
                p = longform.plan(2, "강릉", minutes, name)
                self.assertEqual(p["seconds"], minutes * 60)
                self.assertEqual(sum(b["seconds"] for b in p["blocks"]), p["seconds"])
                start = 0
                for b in p["blocks"]:
                    self.assertEqual(b["start"], start)
                    self.assertTrue(m["min_seconds"] <= b["seconds"] <= m["max_seconds"], (name, minutes, b["seconds"]))
                    start += b["seconds"]

    def test_every_category_keeps_people_rule_and_anchors(self):
        engine, cats = build.load()
        for c in cats:
            p = longform.plan(c["no"], "주제", 2, character="가상의 60대 여성", wardrobe="민트색 니트")
            for b in p["blocks"]:
                for text in (engine["people"], "가상의 60대 여성", "민트색 니트", "16:9"):
                    self.assertIn(text, b["prompt"])
                self.assertEqual("앞 영상의 마지막 장면" in b["prompt"], b["no"] > 1)

    def test_shot_times_are_continuous(self):
        b = longform.plan(1, "국밥", 1)["blocks"][0]
        for i in range(b["shots"]):
            self.assertIn(f"[{i * 5}-{(i + 1) * 5}초]", b["prompt"])

    def test_bad_input_is_refused(self):
        for kw in ({"minutes": 0}, {"model": "없음"}, {"ratio": "1:1"}, {"shot_seconds": 60}, {"minutes": 0.02, "shot_seconds": 1}):
            with self.assertRaises(ValueError):
                longform.plan(1, **kw)

    def test_max_block_and_closeups(self):
        p = longform.plan(2, "강릉", 1, max_block=15)
        self.assertEqual([b["seconds"] for b in p["blocks"]], [15] * 4)
        for b in p["blocks"]:
            for line in b["prompt"].splitlines():
                if "클로즈업" in line:
                    self.assertNotIn("얼굴로", line)
        self.assertNotIn("제품 사진", p["blocks"][0]["prompt"])

    def test_credit_estimate(self):
        self.assertEqual(longform.plan(1, minutes=1, model="muse-2.0")["estimated_credits"], 60)


class Join(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / "p"
        longform.write(longform.plan(1, minutes=8 / 60, model="muse-2.0", shot_seconds=4), self.dir)
        data = json.loads((self.dir / "plan.json").read_text(encoding="utf-8"))
        data["blocks"] = [{**data["blocks"][0], "no": n, "seconds": 1} for n in (1, 2)]
        (self.dir / "plan.json").write_text(json.dumps(data), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def clip(self, no, seconds, sound):
        args = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc=s=320x180:r=24:d={seconds}"]
        if sound:
            args += ["-f", "lavfi", "-i", f"sine=d={seconds}", "-c:a", "aac"]
        run(args + ["-pix_fmt", "yuv420p", str(self.dir / f"{no:02}.mp4")])

    def test_joins_clips_with_and_without_sound(self):
        self.clip(1, 1, True)
        self.clip(2, 1, False)
        info = probe(longform.join(self.dir, self.dir / "final.mp4"))
        self.assertEqual((info["width"], info["height"], info["audio"]), (1920, 1080, True))
        self.assertAlmostEqual(info["duration"], 2, delta=0.1)

    def test_missing_or_wrong_length_stops(self):
        self.clip(1, 3, False)
        with self.assertRaises(ValueError) as e:
            longform.join(self.dir, self.dir / "final.mp4")
        self.assertIn("01.mp4 길이", str(e.exception))
        self.assertIn("02.mp4 없음", str(e.exception))
        self.assertFalse((self.dir / "final.mp4").exists())


if __name__ == "__main__":
    unittest.main()
