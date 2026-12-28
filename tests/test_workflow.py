import json
import math
import shutil
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from video.workflow import media, pipeline, spec
from video.workflow.__main__ import main


class Contract(unittest.TestCase):
    def test_defaults_are_neutral_and_optional_links_stay_empty(self):
        job = spec.validate(spec.template())
        self.assertIsNone(job["metadata"]["link"])
        self.assertEqual(job["benchmarks"], [])
        prompt = spec.generation_prompt(job)
        self.assertIn("not its person's identity", prompt)
        self.assertIn("1.08x exactly once", prompt)
        self.assertIn("no automatic zoom, crop", prompt)

    def test_invalid_settings_do_not_reach_ffmpeg(self):
        for section, key, value in [("output", "speed", math.nan), ("output", "width", 1079),
                                    ("output", "speed", 0), ("audio", "gain", float("inf")),
                                    ("audio", "mode", "automatic"), ("output", "fit", "crop"),
                                    ("preserve", "identity", "yes")]:
            with self.subTest(key=key, value=value):
                job = spec.template()
                job[section][key] = value
                with self.assertRaises(ValueError):
                    spec.validate(job)
        job = spec.template()
        job["output"]["speeed"] = 1.08
        with self.assertRaisesRegex(ValueError, "unknown fields"):
            spec.validate(job)

    def test_timeline_and_range(self):
        job = spec.template()
        job["range"] = {"start": 10, "end": 15}
        job["audio"]["offset_seconds"] = 0.13
        result = spec.timeline(job, 20, 5.04)
        self.assertAlmostEqual(result["duration"], 4.6666666667)
        self.assertAlmostEqual(result["audio_offset_output"], 0.13 / 1.08)
        with self.assertRaisesRegex(ValueError, "exceeds"):
            spec.timeline(job, 12)

    def test_explicit_frame_preservation_and_audio_speed(self):
        job = spec.template()
        timing = spec.timeline(job, 5)
        args = media.render_command(job, timing, "a.mp4", "original.mp4", "out.mp4", True)
        graph = args[args.index("-filter_complex") + 1]
        self.assertEqual(graph.count("atempo="), 1)
        self.assertEqual(graph.count("setpts=(PTS-STARTPTS)/1.08"), 1)
        self.assertNotIn("crop=", graph)
        self.assertIn("pad=", graph)
        self.assertNotIn("-y", args)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
class LocalPipeline(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "source.mp4"
        pulse = self.root / "pulse.wav"
        # A short test impulse, not a soundtrack. Peak at original time 1 second.
        with wave.open(str(pulse), "wb") as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(48000)
            stream.writeframes(b"".join(struct.pack("<h", 10000 if 48000 <= n < 48048 else 0)
                                       for n in range(96000)))
        media.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=180x320:r=30:d=2",
                   "-i", pulse, "-c:v", "libx264", "-c:a", "aac", "-shortest", self.source])
        self.job = spec.template("source_clip")
        self.job["assets"]["source"] = "source.mp4"
        self.job["output"].update(width=180, height=320, speed=2)
        self.path = self.root / "job.json"
        self.write_job()

    def write_job(self):
        pipeline.save(self.path, self.job)

    def test_prepare_and_finish_are_real_outputs_without_hosted_calls(self):
        request = pipeline.prepare(self.path, self.root / "prepare")
        data = pipeline.read(request)
        self.assertEqual(data["generation_state"], "not_submitted")
        self.assertEqual(data["cost_incurred_by_this_command"], 0)
        self.assertTrue((self.root / "prepare/first-frame.png").is_file())
        target = pipeline.finish(self.path, self.root / "out")
        manifest = pipeline.read(target.parent / "manifest.json")
        self.assertEqual(manifest["status"], "awaiting_review")
        self.assertFalse(manifest["published"])
        self.assertTrue(manifest["qa"]["passed"])
        self.assertFalse(manifest["qa"]["direct_listening"])
        self.assertAlmostEqual(media.probe(target)["duration"], 1, delta=0.05)
        self.assertEqual(len(manifest["qa"]["frames"]), 5)
        self.assertTrue((target.parent / "cover.png").is_file())
        with self.assertRaises(FileExistsError):
            pipeline.finish(self.path, target.parent)

    def test_positive_and_negative_audio_offsets_are_scaled_once(self):
        for offset in (0.2, -0.2):
            with self.subTest(offset=offset):
                self.job["audio"].update(offset_seconds=offset, fade_in=0, fade_out=0)
                self.write_job()
                target = pipeline.finish(self.path, self.root / str(offset))
                pcm = media.run(["ffmpeg", "-v", "error", "-i", target, "-vn", "-ac", "1", "-ar", "48000",
                                 "-f", "f32le", "pipe:1"], binary=True)
                samples = [abs(v[0]) for v in struct.iter_unpack("<f", pcm)]
                time = max(range(len(samples)), key=samples.__getitem__) / 48000
                self.assertAlmostEqual(time, (1 + offset) / 2, delta=0.04)

    def test_generated_result_requires_matching_job_hash_and_portrait(self):
        self.job["mode"] = "motion_edit"
        self.write_job()
        receipt = pipeline.register_result(self.path, self.source, self.root / "result.json",
                                           "external-app", "selected-model", "job-example", 0)
        target = pipeline.finish(self.path, self.root / "out", receipt)
        self.assertTrue(target.is_file())
        with self.assertRaises(FileExistsError):
            pipeline.register_result(self.path, self.source, receipt, "app", "model", "id")
        self.job["intent"] = "A different action"
        self.write_job()
        with self.assertRaisesRegex(ValueError, "changed"):
            pipeline.finish(self.path, self.root / "stale", receipt)

    def test_wide_result_and_missing_audio_fail_before_output_creation(self):
        silent = self.root / "wide.mp4"
        media.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=blue:s=320x180:r=30:d=1", silent])
        self.job["mode"] = "motion_edit"
        self.write_job()
        receipt = pipeline.register_result(self.path, silent, self.root / "wide.json", "app", "model", "wide")
        with self.assertRaisesRegex(ValueError, "Aspect ratio"):
            pipeline.finish(self.path, self.root / "rejected", receipt)
        self.assertFalse((self.root / "rejected").exists())
        self.job["output"]["fit"] = "contain"
        self.job["audio"]["mode"] = "generated"
        self.write_job()
        receipt = pipeline.register_result(self.path, silent, self.root / "silent.json", "app", "model", "silent")
        with self.assertRaisesRegex(ValueError, "no audio"):
            pipeline.finish(self.path, self.root / "silent-reject", receipt)
        self.job["audio"]["mode"] = "none"
        self.write_job()
        receipt = pipeline.register_result(self.path, silent, self.root / "muted.json", "app", "model", "silent")
        target = pipeline.finish(self.path, self.root / "contain", receipt)
        self.assertFalse(media.probe(target)["audio"])

    def test_review_is_bound_to_actual_final_and_never_publishes(self):
        target = pipeline.finish(self.path, self.root / "out")
        with self.assertRaisesRegex(ValueError, "listening"):
            pipeline.review(target.parent, "test-operator", "pass", "not_applicable", "Test evidence")
        # Contract test only: not evidence of a human reviewing these synthetic fixtures.
        status = pipeline.review(target.parent, "test-operator", "pass", "pass", "Synthetic test assertion")
        self.assertEqual(status, "ready")
        self.assertFalse(pipeline.read(target.parent / "manifest.json")["published"])
        with target.open("ab") as stream:
            stream.write(b"changed")
        with self.assertRaisesRegex(ValueError, "changed"):
            pipeline.review(target.parent, "test-operator", "pass", "pass", "Synthetic test assertion")

    def test_changed_result_missing_receipt_and_remote_source_are_rejected(self):
        self.job["mode"] = "motion_edit"
        self.write_job()
        with self.assertRaisesRegex(ValueError, "requires --result"):
            pipeline.finish(self.path, self.root / "no-result")
        generated = self.root / "generated.mp4"
        shutil.copy2(self.source, generated)
        receipt = pipeline.register_result(self.path, generated, self.root / "receipt.json", "app", "model", "id")
        with generated.open("ab") as f:
            f.write(b"modified")
        with self.assertRaisesRegex(ValueError, "changed after registration"):
            pipeline.finish(self.path, self.root / "changed", receipt)
        self.job["assets"]["source"] = "https://example.invalid/source.mp4"
        self.write_job()
        with self.assertRaisesRegex(ValueError, "local file"):
            pipeline.load_job(self.path)

    def test_loud_audio_fails_qa_and_cannot_be_marked_ready(self):
        self.job["audio"].update(gain=4, fade_in=0, fade_out=0)
        self.write_job()
        out = self.root / "loud"
        with self.assertRaisesRegex(ValueError, "Technical QA failed"):
            pipeline.finish(self.path, out)
        manifest = pipeline.read(out / "manifest.json")
        self.assertEqual(manifest["status"], "qa_failed")
        self.assertFalse(manifest["qa"]["checks"]["audio_not_clipping"])
        with self.assertRaisesRegex(ValueError, "Technical QA"):
            pipeline.review(out, "test", "pass", "pass", "Must not bypass technical failure")

    def test_cli_init_and_source_range(self):
        path = self.root / "new.json"
        main(["init", str(path), "--mode", "source_clip", "--category", "17"])
        self.assertEqual(pipeline.read(path)["category"], 17)
        self.job["range"] = {"start": 0.5, "end": 1.5}
        self.write_job()
        target = pipeline.finish(self.path, self.root / "trim")
        self.assertAlmostEqual(media.probe(target)["duration"], 0.5, delta=0.05)


if __name__ == "__main__":
    unittest.main()
