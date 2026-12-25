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


if __name__ == "__main__":
    unittest.main()
