import math
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from video import keyframes, motion
from video.reverse import probe, run

SIZES = [(1080, 1920), (1920, 1080), (1080, 1080)]


def ssim(a, b):
    log = run(["ffmpeg", "-hide_banner", "-i", str(a), "-i", str(b), "-lavfi",
               "[0:v]scale=90:160,setsar=1[x];[1:v]scale=90:160,setsar=1[y];[x][y]ssim", "-f", "null", "-"]).stderr
    return float(re.search(r"All:([\d.]+)", log)[1])


class Presets(unittest.TestCase):
    def setUp(self):
        self.all = motion.presets()

    def test_library_has_named_moves_with_prompt_and_korean_label(self):
        self.assertGreaterEqual(len(self.all), 20)
        for must in ("static", "dolly_in", "dolly_out", "crash_zoom_in", "orbit_left", "orbit_right", "crane_up",
                     "crane_down", "pan_left", "tilt_up", "handheld", "whip_pan", "push_in_face", "bullet_time",
                     "fpv_drone", "snorricam"):
            self.assertIn(must, self.all)
        for k, p in self.all.items():
            self.assertTrue(p["prompt"].isascii() and len(p["prompt"]) > 20, k)
            self.assertTrue(p["ko"] and not p["ko"].isascii(), k)
            self.assertEqual(motion.prompt_for(k), p["prompt"])
            self.assertIn(p["local"].get("ease", "linear"), motion.EASES, k)

    def test_unknown_preset_is_an_error(self):
        with self.assertRaises(ValueError):
            motion.prompt_for("moon_jump")

    def test_eases_start_at_zero_and_end_at_one(self):
        for name, e in motion.EASES.items():
            f = lambda p: motion.evaluate(e.replace("@", str(p)), 0)
            self.assertAlmostEqual(f(0), 0, places=6, msg=name)
            self.assertAlmostEqual(f(1), 0 if name == "pingpong" else 1, places=3, msg=name)

    def test_every_frame_stays_inside_the_picture_without_the_guard(self):
        """No black edges: the raw window, rolled and shaken, never leaves the source picture."""
        for k in self.all:
            for w, h in SIZES:
                for loop in (False, True):
                    for i, (z, cx, cy, roll) in enumerate(motion.params(k, 30, 5, loop)):
                        self.assertGreaterEqual(z, 1 - 1e-9, k)
                        for x, y in motion.corners(z, cx, cy, roll, w, h):
                            self.assertTrue(-0.5 <= x <= w + 0.5 and -0.5 <= y <= h + 0.5,
                                            f"{k} {w}x{h} loop={loop} frame {i}: {x:.1f},{y:.1f}")

    def test_moves_are_distinct_and_static_does_not_move(self):
        seen = {}
        for k in self.all:
            frames = motion.params(k, 30, 5)
            sig = tuple(round(v, 3) for f in frames[::15] for v in f)
            self.assertNotIn(sig, seen, f"{k} moves like {seen.get(sig)}")
            seen[sig] = k
            moving = len(set(frames)) > 1
            self.assertEqual(moving, k != "static", k)

    def test_motion_is_smooth_no_jumps(self):
        """Frame to frame the window moves less than 2% of the picture, except the two fast moves."""
        for k in self.all:
            limit = 0.12 if k in ("crash_zoom_in", "crash_zoom_out", "whip_pan") else 0.02
            frames = motion.params(k, 30, 5)
            for a, b in zip(frames, frames[1:]):
                self.assertLess(abs(b[1] - a[1]) + abs(b[2] - a[2]) + abs(1 / b[0] - 1 / a[0]), limit, k)

    def test_loop_ends_where_it_starts(self):
        for k in ("dolly_in", "handheld", "snorricam", "orbit_left"):
            ex = motion.expressions(k, 30, 4, loop=True)
            for key in ("zoom", "cx", "cy", "roll"):
                self.assertAlmostEqual(motion.evaluate(ex[key], 0), motion.evaluate(ex[key], ex["frames"]),
                                       places=6, msg=f"{k} {key}")

    def test_focus_moves_the_end_point(self):
        z, cx, cy, _ = motion.params("push_in_face", 30, 2, focus=(0.45, 0.3))[-1]
        self.assertAlmostEqual((cx, cy), (0.45, 0.3))

    def test_filter_is_per_frame_subpixel_and_sized(self):
        f = motion.ffmpeg_filter("orbit_left", 1080, 1920, 30, 5)
        self.assertIn("perspective=", f)
        self.assertIn("interpolation=cubic:eval=frame", f)
        self.assertIn("scale=2160:3840", f)  # supersampled
        self.assertTrue(f.endswith("scale=1080:1920:flags=lanczos,setsar=1,format=yuv420p"))
        self.assertNotIn("FRAME", f)
        self.assertIn("in/149", f)
        self.assertIn("tmix", motion.ffmpeg_filter("whip_pan", 1080, 1920, 30, 5))


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
class Render(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.photo = self.dir / "photo.png"
        run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x240", "-frames:v", "1", str(self.photo)])

    def frames_of(self, clip):
        out = self.dir / clip.stem
        out.mkdir()
        got = keyframes.extract(clip, out)
        return got["first"], got["last"]

    def render(self, preset, **kw):
        out = self.dir / f"{preset}-{len(list(self.dir.iterdir()))}.mp4"
        args = dict(seconds=1, w=180, h=320, fps=12, supersample=1, speed="ultrafast")
        args.update(kw)
        return motion.render(kw.pop("src", self.photo), preset, out, **{k: v for k, v in args.items() if k != "src"})

    def test_still_becomes_a_real_vertical_clip(self):
        clip = self.render("dolly_in")
        info = probe(clip)
        self.assertEqual((info["width"], info["height"], info["audio"]), (180, 320, False))
        self.assertAlmostEqual(info["duration"], 1, delta=0.1)

    def test_static_holds_and_crash_zoom_changes_the_picture(self):
        first, last = self.frames_of(self.render("static"))
        self.assertGreater(ssim(first, last), 0.98)
        first, last = self.frames_of(self.render("crash_zoom_in"))
        self.assertLess(ssim(first, last), 0.9)

    def test_loop_comes_back(self):
        first, last = self.frames_of(self.render("dolly_in", loop=True, seconds=2))
        self.assertGreater(ssim(first, last), 0.9)

    def test_clip_input_and_parallax(self):
        clip = self.dir / "in.mp4"
        run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x240:r=24:d=0.5", "-pix_fmt", "yuv420p",
             str(clip)])
        info = probe(self.render("handheld", src=clip, seconds=1.5))  # loops a short clip
        self.assertAlmostEqual(info["duration"], 1.5, delta=0.1)
        par = motion.render_parallax(self.photo, self.dir / "par.mp4", seconds=1, w=180, h=320, fps=12,
                                     supersample=1, speed="ultrafast")
        self.assertEqual(probe(par)["height"], 320)
        with self.assertRaises(ValueError):
            motion.render_parallax(clip, self.dir / "x.mp4")

    def test_between_starts_on_start_and_ends_on_end(self):
        red, blue = self.dir / "red.png", self.dir / "blue.png"
        for p, c in ((red, "red"), (blue, "blue")):
            run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color={c}:s=180x320", "-frames:v", "1", str(p)])
        clip = keyframes.between(red, blue, "dolly_in", self.dir / "b.mp4", seconds=2, w=180, h=320, fps=12,
                                 supersample=1, speed="ultrafast")
        first, last = self.frames_of(clip)
        self.assertGreater(ssim(first, red), ssim(first, blue) + 0.1)
        self.assertGreater(ssim(last, blue), ssim(last, red) + 0.1)
        frames = run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v", "-show_entries",
                      "stream=nb_read_frames", "-of", "csv=p=0", str(clip)]).stdout.strip().strip(",")
        self.assertEqual(int(frames), 24)

    def test_request_describes_start_and_end(self):
        shot = {"no": 2, "seconds": 5, "prompt": "p", "camera": "dolly_in"}
        r = keyframes.request(shot, "a.jpg", "b.jpg", 7)
        self.assertEqual((r["start_frame"], r["end_frame"], r["seed"]), ("a.jpg", "b.jpg", 7))
        self.assertEqual(r["camera_prompt"], motion.prompt_for("dolly_in"))
        self.assertIsNone(keyframes.request({**shot, "camera": None}, None)["camera_prompt"])


if __name__ == "__main__":
    unittest.main()
