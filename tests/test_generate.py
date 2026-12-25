import json
import shutil
import tempfile
import unittest
from pathlib import Path

from video import generate as g
from video.reverse import probe, run


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
class Pipeline(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)

    def test_four_shots_and_voice_become_one_vertical_video(self):
        voice = self.dir / "voice.wav"
        run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=d=2", str(voice)])
        final = g.generate(5, self.dir / "out", g.Test(), "컵", seconds=1, takes=2, voice=voice)
        info = probe(final)
        self.assertEqual((info["width"], info["height"], info["audio"]), (1080, 1920, True))
        self.assertAlmostEqual(info["duration"], 4, delta=0.2)
        report = json.loads((self.dir / "out/report.json").read_text(encoding="utf-8"))
        self.assertEqual([r["takes"] for r in report], [2] * 4)
        self.assertIsNone(report[0]["match"])
        self.assertTrue(all(r["match"] is not None for r in report[1:]))

    def test_take_that_continues_the_previous_shot_wins(self):
        for name, color in (("1", "red"), ("2", "blue"), ("2b", "red"), ("3", "red"), ("4", "red")):
            run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color={color}:s=360x640:d=1:r=24",
                 "-pix_fmt", "yuv420p", str(self.dir / f"{name}.mp4")])
        g.generate(1, self.dir / "out", g.Files(self.dir))
        report = json.loads((self.dir / "out/report.json").read_text(encoding="utf-8"))
        self.assertEqual(report[1]["chosen"], "2b.mp4")

    def test_missing_clip_and_existing_output_stop(self):
        with self.assertRaises(FileNotFoundError):
            g.generate(1, self.dir / "out", g.Files(self.dir))
        with self.assertRaises(FileExistsError):
            g.generate(1, self.dir / "out", g.Test())

    def test_repeated_first_frame_is_dropped_at_the_join(self):
        for name in "1234":  # every clip starts on the previous clip's last picture
            run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=360x640:d=1:r=24",
                 "-pix_fmt", "yuv420p", str(self.dir / f"{name}.mp4")])
        final = g.generate(1, self.dir / "out", g.Files(self.dir))
        report = json.loads((self.dir / "out/report.json").read_text(encoding="utf-8"))
        self.assertEqual([r["dropped_first_frame"] for r in report], [False, True, True, True])
        self.assertAlmostEqual(probe(final)["duration"], 4 - 3 / 24, delta=0.04)

    def test_plan_motion_keyframes_with_the_photo_backend(self):
        photo, end = self.dir / "1.png", self.dir / "3.png"
        run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x240", "-frames:v", "1", str(photo)])
        run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=blue:s=320x240", "-frames:v", "1", str(end)])
        still = g.Still(photo, size=(180, 320), fps=12, supersample=1, speed="ultrafast")
        final = g.generate(5, self.dir / "out", still, "컵", seconds=1, reference=photo, plan=4,
                           keyframes_dir=self.dir)
        self.assertAlmostEqual(probe(final)["duration"], 4, delta=0.1)
        out = self.dir / "out"
        report = json.loads((out / "report.json").read_text(encoding="utf-8"))
        self.assertEqual([r["transition"] for r in report], ["open", "continuous", "continuous", "cut"])
        self.assertTrue(report[0]["chosen"].endswith(report[0]["camera"] + ".mp4"))
        requests = json.loads((out / "requests.json").read_text(encoding="utf-8"))
        self.assertEqual(requests[1]["end_frame"], str(end))
        self.assertEqual(requests[2]["start_frame"], str(end))
        self.assertEqual(requests[3]["start_frame"], str(photo))  # a cut restarts from the reference
        self.assertIn("Shot 4", (out / "multishot.txt").read_text(encoding="utf-8"))
        self.assertTrue((out / "plan.json").exists())

    def test_motion_flag_adds_camera_to_the_plain_storyboard(self):
        shots = g.shot_list(5, "컵", 5, motion_id="crash_zoom_in")["shots"]
        self.assertEqual(len(shots), 4)
        self.assertTrue(all("crash zoom in" in s["prompt"] and s["camera"] == "crash_zoom_in" for s in shots))
        self.assertEqual(g.shot_list(5, "컵", 5)["shots"], g.storyboard(5, "컵", 5))


if __name__ == "__main__":
    unittest.main()
