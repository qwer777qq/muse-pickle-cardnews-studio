"""Multi-shot video pipeline modelled on the stages in the public Seedance papers.

  storyboard -> shot takes -> pick a take -> carry the last frame -> join -> voice

Backends:
  files  clips you already made in Muse, Pickle or Higgsfield (1.mp4, 1b.mp4, 2.mp4 ...)
  wan    open Wan2.2 TI2V-5B weights on your own GPU (pip install -r video/requirements-gpu.txt)
  still  no model: animate a photo with camera presets (video/motion.py), real MP4 output
  test   moving colour cards, only for checking the pipeline

Options from the Seedance/Higgsfield feature set, all independent re-implementations:
  --plan N       multi-shot plan (video/shotplan.py): shot size, camera, transition, anchors
  --motion ID    one camera preset for every shot (video/motion_presets.json)
  --keyframes D  D/1.jpg, D/2.jpg ...: shot K starts on K.jpg and ends on (K+1).jpg

This is an independent implementation. It contains no Seedance weights or code.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from video import build, keyframes, motion, shotplan  # noqa: E402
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


class Still:
    """Image to video without a model: the photo moves with the shot's camera preset.

    Takes after the first use other presets so the scorer has real choices."""
    alternates = ["dolly_in", "orbit_right", "pan_left", "handheld", "crane_up"]

    def __init__(self, reference=None, size=(1080, 1920), fps=30, supersample=2, loop=False, parallax=False,
                 speed="slow"):
        self.reference, self.size, self.fps, self.supersample = reference, size, fps, supersample
        self.loop, self.parallax, self.speed = loop, parallax, speed

    def takes(self, shot, first_frame, out, count):
        src = shot.get("start_frame") or self.reference or first_frame
        if not src:
            raise ValueError("still: --reference 사진이 필요합니다.")
        wanted = shot.get("camera") or "dolly_in"
        presets = [wanted] + [p for p in self.alternates if p != wanted]
        w, h = self.size
        made = []
        for n in range(count):
            preset = presets[n % len(presets)]
            p = out / f"take-{shot['no']}-{n + 1}-{'parallax' if self.parallax and n == 0 else preset}.mp4"
            common = dict(seconds=shot["seconds"], w=w, h=h, fps=self.fps, supersample=self.supersample,
                          speed=self.speed)
            if self.parallax and n == 0:
                motion.render_parallax(src, p, **common)
            elif shot.get("end_frame"):
                keyframes.between(src, shot["end_frame"], preset, p, **common)
            else:
                motion.render(src, preset, p, loop=self.loop, **common)
            made.append(p)
        return made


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


FIT = "scale=360:640:force_original_aspect_ratio=increase,crop=360:640,setsar=1"  # same framing as join


def score(clip, first_frame):
    """Higher is better: sharp picture, and a start that matches the previous shot."""
    log = run(["ffmpeg", "-hide_banner", "-i", str(clip), "-an", "-vf", "blurdetect", "-f", "null", "-"]).stderr
    blur = re.search(r"blur mean:\s*([\d.]+)", log)
    result = {"blur": float(blur[1]) if blur else None, "match": None}
    if first_frame:
        log = run(["ffmpeg", "-hide_banner", "-i", str(clip), "-i", str(first_frame), "-frames:v", "1", "-lavfi",
                   f"[0:v]{FIT}[a];[1:v]{FIT}[b];[a][b]ssim", "-f", "null", "-"]).stderr
        result["match"] = float(re.search(r"All:([\d.]+)", log)[1])
    result["score"] = round((result["match"] or 0) - (result["blur"] or 0) / 20, 4)
    return result


def last_frame(clip, target):
    return keyframes.last_frame(clip, target)


DUPLICATE = 0.95  # SSIM above this: the shot's first frame repeats the previous last frame


def join(clips, voice, target, drop=None):
    """Frame-accurate join at 1080x1920, 30 fps, BT.709.

    drop[i] removes clip i's first frame when it only repeats the previous clip's last frame
    (image-to-video from a last frame starts on that exact picture), so the join does not stall."""
    drop = drop or [False] * len(clips)
    args, chain, length = ["ffmpeg", "-v", "error", "-n"], "", 0.0
    for i, clip in enumerate(clips):
        info = probe(clip)
        args += ["-i", str(clip)]
        trim = "trim=start_frame=1," if drop[i] else ""
        length += info["duration"] - (1 / info["fps"] if drop[i] and info["fps"] else 0)
        chain += (f"[{i}:v]{trim}setpts=PTS-STARTPTS,scale=1080:1920:force_original_aspect_ratio=increase:"
                  f"flags=lanczos:out_color_matrix=bt709:out_range=tv,crop=1080:1920,fps=30,setsar=1,"
                  f"format=yuv420p[v{i}];")
    chain += "".join(f"[v{i}]" for i in range(len(clips))) + f"concat=n={len(clips)}:v=1[v]"
    if voice:
        args += ["-i", str(voice)]
    args += ["-filter_complex", chain, "-map", "[v]"]
    if voice:  # pad a short voice; stop at the picture's end so nothing runs past it
        args += ["-map", f"{len(clips)}:a", "-af", "apad", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                 "-t", f"{length:.3f}"]
    run(args + ["-crf", "16", "-preset", "slow", *motion.ENCODE, str(target)])


def shot_list(number, topic, seconds, plan=0, motion_id=None, seed=None):
    """Plain storyboard (unchanged default), a full multi-shot plan, or a storyboard with one camera move."""
    if plan:
        return shotplan.plan(number, topic, plan, seconds, motion_id, seed)
    shots = storyboard(number, topic, seconds)
    if motion_id:
        phrase = motion.prompt_for(motion_id)
        for s in shots:
            s["camera"] = motion_id
            s["prompt"] += f" 카메라: {motion.get(motion_id)['ko']} ({phrase})."
    return {"shots": shots}


def find_keyframes(folder):
    if not folder:
        return {}
    return {int(p.stem): p for p in Path(folder).iterdir() if p.stem.isdigit() and motion.is_image(p)}


def generate(number, out, backend, topic="", seconds=5, takes=1, reference=None, voice=None,
             plan=0, motion_id=None, keyframes_dir=None, seed=None):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)  # never overwrite an earlier result
    planned = shot_list(number, topic, seconds, plan, motion_id, seed)
    if plan:
        (out / "plan.json").write_text(json.dumps(planned, ensure_ascii=False, indent=1), encoding="utf-8")
        (out / "multishot.txt").write_text(planned["multishot"], encoding="utf-8")
    keys = find_keyframes(keyframes_dir)
    seed = planned.get("anchors", {}).get("seed", seed)
    previous, chosen, drops, report, requests = None, [], [], [], []
    for shot in planned["shots"]:
        no = shot["no"]
        chained = shot.get("transition", "continuous") in ("open", "continuous", "whip")
        frame = keys.get(no) or (previous if previous and chained else reference)
        shot["start_frame"] = str(keys[no]) if no in keys else None
        shot["end_frame"] = str(keys[no + 1]) if no + 1 in keys else None
        requests.append(keyframes.request(shot, frame, shot["end_frame"], seed))
        rated = [(score(p, frame), p) for p in backend.takes(shot, frame, out, takes)]
        best, clip = max(rated, key=lambda r: r[0]["score"])
        drop = bool(previous and frame == previous and (best["match"] or 0) >= DUPLICATE)
        chosen.append(clip)
        drops.append(drop)
        report.append({**shot, "chosen": clip.name, **best, "takes": len(rated), "dropped_first_frame": drop})
        previous = last_frame(clip, out / f"last-{no}.jpg")
        (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1, default=str),
                                         encoding="utf-8")
    (out / "requests.json").write_text(json.dumps(requests, ensure_ascii=False, indent=1, default=str),
                                       encoding="utf-8")
    join(chosen, voice, out / "final.mp4", drops)
    return out / "final.mp4"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("category", type=int, help="1~32")
    p.add_argument("out")
    p.add_argument("--backend", choices=["files", "wan", "still", "test"], default="files")
    p.add_argument("--topic", default="")
    p.add_argument("--clips", help="files: 1.mp4~4.mp4가 있는 폴더")
    p.add_argument("--reference", help="첫 장면으로 쓸 사진 (본인·동의받은 사람·제품)")
    p.add_argument("--voice", help="합칠 음성 파일")
    p.add_argument("--seconds", type=int, default=5)
    p.add_argument("--takes", type=int, default=1, help="컷마다 만들 후보 수")
    p.add_argument("--plan", type=int, default=0, help="컷 수. 컷마다 크기·카메라·전환·고정 요소를 정함")
    p.add_argument("--motion", help="모든 컷에 같은 카메라 움직임 (python video/motion.py --list)")
    p.add_argument("--keyframes", help="1.jpg, 2.jpg ... 컷 K는 K.jpg에서 시작해 K+1.jpg로 끝남")
    p.add_argument("--seed", type=int)
    p.add_argument("--loop", action="store_true", help="still: 끝이 처음으로 돌아오는 움직임")
    p.add_argument("--parallax", action="store_true", help="still: 첫 후보를 두 겹 시차 반복 영상으로")
    p.add_argument("--supersample", type=int, default=2, help="still: 크게 계산 후 줄이는 배수")
    a = p.parse_args()
    if a.backend == "files":
        backend = Files(a.clips)
    elif a.backend == "wan":
        backend = Wan()
    elif a.backend == "still":
        backend = Still(a.reference, supersample=a.supersample, loop=a.loop, parallax=a.parallax)
    else:
        backend = Test()
    print(generate(a.category, a.out, backend, a.topic, a.seconds, a.takes, a.reference, a.voice,
                   a.plan, a.motion, a.keyframes, a.seed))


if __name__ == "__main__":
    main()
