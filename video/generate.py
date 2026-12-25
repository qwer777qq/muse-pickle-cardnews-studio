"""Multi-shot video pipeline modelled on the stages in the public Seedance papers.

  storyboard -> shot takes -> pick a take -> carry the last frame -> join -> voice

Backends:
  files  clips you already made in Muse, Pickle or Higgsfield (1.mp4, 1b.mp4, 2.mp4 ...)
  wan    open Wan2.2 TI2V-5B weights on your own GPU (pip install -r video/requirements-gpu.txt)
  test   moving colour cards, only for checking the pipeline

This is an independent implementation. It contains no Seedance weights or code.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from video import build  # noqa: E402
from video.reverse import probe, run  # noqa: E402

FPS = 24


def storyboard(number, topic, seconds):
    engine, cats = build.load()
    c = next((c for c in cats if c["no"] == number), None)
    if not c:
        raise ValueError("카테고리는 1~32입니다.")
    head = f"주제: {topic}. " if topic else ""
    return [{"no": i, "seconds": seconds, "prompt": head + text.replace("10초, 한 컷", f"{seconds}초, 한 컷")}
            for i, text in enumerate(build.clips(c, engine), 1)]


class Files:
    def __init__(self, folder):
        if not folder:
            raise ValueError("--clips 폴더가 필요합니다.")
        self.folder = Path(folder)

    def takes(self, shot, first_frame, out, count):
        found = sorted(p for p in self.folder.glob("*.mp4") if re.fullmatch(rf"{shot['no']}[a-z]?", p.stem))
        if not found:
            raise FileNotFoundError(f"{self.folder}에 {shot['no']}.mp4가 없습니다.")
        return found


class Test:
    def takes(self, shot, first_frame, out, count):
        made = []
        for n in range(count):
            p = out / f"take-{shot['no']}-{n + 1}.mp4"
            run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                 f"testsrc2=s=360x640:r={FPS}:d={shot['seconds']},hue=h={shot['no'] * 80 + n * 20}",
                 "-pix_fmt", "yuv420p", str(p)])
            made.append(p)
        return made


class Wan:
    """One model for text-to-video (first shot) and image-to-video (every later shot)."""
    model = "Wan-AI/Wan2.2-TI2V-5B-Diffusers"

    def __init__(self):
        import torch
        from diffusers import AutoencoderKLWan, WanImageToVideoPipeline, WanPipeline
        if not torch.cuda.is_available():
            raise RuntimeError("NVIDIA GPU용 PyTorch가 필요합니다.")
        vae = AutoencoderKLWan.from_pretrained(self.model, subfolder="vae", torch_dtype=torch.float32)
        self.text = WanPipeline.from_pretrained(self.model, vae=vae, torch_dtype=torch.bfloat16)
        self.image = WanImageToVideoPipeline(**self.text.components)
        for pipe in (self.text, self.image):
            pipe.enable_sequential_cpu_offload()  # slow, but the only mode aimed at small GPUs
        vae.enable_tiling()
        self.torch = torch

    def takes(self, shot, first_frame, out, count):
        from diffusers.utils import export_to_video, load_image
        frames = min(shot["seconds"] * FPS, 120) // 4 * 4 + 1
        made = []
        for n in range(count):
            args = dict(prompt=shot["prompt"], height=1280, width=704, num_frames=frames,
                        negative_prompt="글자, 워터마크, 로고, 일그러진 손, 흐림, 정지 화면",
                        generator=self.torch.Generator("cpu").manual_seed(shot["no"] * 100 + n))
            if first_frame:
                result = self.image(image=load_image(str(first_frame)).resize((704, 1280)), **args)
            else:
                result = self.text(**args)
            p = out / f"take-{shot['no']}-{n + 1}.mp4"
            export_to_video(result.frames[0], str(p), fps=FPS)
            made.append(p)
        return made


def score(clip, first_frame):
    """Higher is better: sharp picture, and a start that matches the previous shot."""
    log = run(["ffmpeg", "-hide_banner", "-i", str(clip), "-an", "-vf", "blurdetect", "-f", "null", "-"]).stderr
    blur = re.search(r"blur mean:\s*([\d.]+)", log)
    result = {"blur": float(blur[1]) if blur else None, "match": None}
    if first_frame:
        log = run(["ffmpeg", "-hide_banner", "-i", str(clip), "-i", str(first_frame), "-frames:v", "1", "-lavfi",
                   "[0:v]scale=360:640,setsar=1[a];[1:v]scale=360:640,setsar=1[b];[a][b]ssim", "-f", "null", "-"]).stderr
        result["match"] = float(re.search(r"All:([\d.]+)", log)[1])
    result["score"] = round((result["match"] or 0) - (result["blur"] or 0) / 20, 4)
    return result


def last_frame(clip, target):
    run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.5", "-i", str(clip), "-update", "1", "-q:v", "2", str(target)])
    return target


def join(clips, voice, target):
    args, chain = ["ffmpeg", "-v", "error", "-n"], ""
    for i, clip in enumerate(clips):
        args += ["-i", str(clip)]
        chain += (f"[{i}:v]scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,"
                  f"crop=1080:1920,fps=30,setsar=1,format=yuv420p[v{i}];")
    chain += "".join(f"[v{i}]" for i in range(len(clips))) + f"concat=n={len(clips)}:v=1[v]"
    if voice:
        args += ["-i", str(voice)]
    args += ["-filter_complex", chain, "-map", "[v]"]
    if voice:  # pad a short voice; stop at the picture's end so nothing runs past it
        args += ["-map", f"{len(clips)}:a", "-af", "apad", "-c:a", "aac",
                 "-t", str(sum(probe(c)["duration"] for c in clips))]
    run(args + ["-c:v", "libx264", "-crf", "18", "-movflags", "+faststart", str(target)])


def generate(number, out, backend, topic="", seconds=5, takes=1, reference=None, voice=None):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)  # never overwrite an earlier result
    frame, chosen, report = reference, [], []
    for shot in storyboard(number, topic, seconds):
        rated = [(score(p, frame), p) for p in backend.takes(shot, frame, out, takes)]
        best, clip = max(rated, key=lambda r: r[0]["score"])
        chosen.append(clip)
        report.append({**shot, "chosen": clip.name, **best, "takes": len(rated)})
        frame = last_frame(clip, out / f"last-{shot['no']}.jpg")
        (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    join(chosen, voice, out / "final.mp4")
    return out / "final.mp4"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("category", type=int, help="1~32")
    p.add_argument("out")
    p.add_argument("--backend", choices=["files", "wan", "test"], default="files")
    p.add_argument("--topic", default="")
    p.add_argument("--clips", help="files: 1.mp4~4.mp4가 있는 폴더")
    p.add_argument("--reference", help="첫 장면으로 쓸 사진 (본인·동의받은 사람·제품)")
    p.add_argument("--voice", help="합칠 음성 파일")
    p.add_argument("--seconds", type=int, default=5)
    p.add_argument("--takes", type=int, default=1, help="컷마다 만들 후보 수")
    a = p.parse_args()
    backend = Files(a.clips) if a.backend == "files" else Wan() if a.backend == "wan" else Test()
    print(generate(a.category, a.out, backend, a.topic, a.seconds, a.takes, a.reference, a.voice))


if __name__ == "__main__":
    main()
