"""Start and end frames (first-last frame control).

python video/keyframes.py extract clip.mp4 out_dir          # first.jpg, last.jpg
python video/keyframes.py between start.jpg end.jpg out.mp4 --motion dolly_in --seconds 5

Many generators accept a start image and some also an end image for one clip. This module
pulls those frames out of clips, writes the request as JSON for you to fill into the app by
hand (it calls no app or private API), and has a local stand-in: move the start picture,
cross-fade to the end picture. The stand-in is a dissolve, not generated in-between motion.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from video import motion  # noqa: E402
from video.reverse import run  # noqa: E402


SETTLE = {"id": "settle", "ko": "멈추기", "prompt": "", "local": {"zoom": [1.06, 1.0], "ease": "inout"}}


def first_frame(clip, target):
    run(["ffmpeg", "-v", "error", "-y", "-i", str(clip), "-frames:v", "1", "-q:v", "2", str(target)])
    return Path(target)


def last_frame(clip, target):
    """The clip's real last decoded frame (keeps overwriting until the end)."""
    run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.5", "-i", str(clip), "-update", "1", "-q:v", "2", str(target)])
    return Path(target)


def extract(clip, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    return {"first": first_frame(clip, out_dir / "first.jpg"), "last": last_frame(clip, out_dir / "last.jpg")}


def request(shot, start=None, end=None, seed=None):
    """What to type and upload into an image-to-video app for one shot."""
    cam = shot.get("camera")
    if end:
        how = "시작·끝 사진을 모두 받는 앱이면 두 장을 넣고, 한 장만 받으면 시작 사진만 넣어."
    elif start:
        how = "시작 사진(이미지→영상)으로 넣어."
    else:
        how = "사진 없이 글로 만들어."
    return {"shot": shot["no"], "seconds": shot["seconds"], "prompt": shot["prompt"],
            "camera": cam, "camera_prompt": motion.prompt_for(cam) if cam else None,
            "start_frame": str(start) if start else None, "end_frame": str(end) if end else None,
            "seed": seed, "how": how}


def between(start, end, preset, out, seconds=5, w=1080, h=1920, fps=30, supersample=2, crf=16, speed="slow"):
    """Local stand-in for start+end frame generation: the start picture moves with the camera
    preset and dissolves, over the middle 30% of the clip, into the end picture, which settles
    so the last frame is the end picture exactly as given."""
    n = motion.frames(fps, seconds)
    seg = (round(n * 0.65) + 2) / fps  # two spare frames; -frames:v cuts to exactly n
    fade, offset = round(n * 0.3) / fps, (n - round(n * 0.65)) / fps
    a = motion.ffmpeg_filter(preset, w, h, fps, seg, supersample)
    b = motion.ffmpeg_filter(SETTLE, w, h, fps, seg, supersample)
    graph = (f"[0:v]{a}[a];[1:v]{b}[b];[a][b]xfade=transition=fade:duration={fade:.4f}:offset={offset:.4f},"
             "format=yuv420p")
    run(["ffmpeg", "-v", "error", "-y", "-i", str(start), "-i", str(end), "-filter_complex", graph,
         "-frames:v", str(n), "-an", "-r", str(fps), "-crf", str(crf), "-preset", speed, *motion.ENCODE, str(out)])
    return Path(out)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract")
    e.add_argument("clip")
    e.add_argument("out")
    b = sub.add_parser("between")
    b.add_argument("start")
    b.add_argument("end")
    b.add_argument("out")
    b.add_argument("--motion", default="dolly_in")
    b.add_argument("--seconds", type=float, default=5)
    a = p.parse_args()
    if a.cmd == "extract":
        print(json.dumps({k: str(v) for k, v in extract(a.clip, a.out).items()}, ensure_ascii=False))
    else:
        print(between(a.start, a.end, a.motion, a.out, a.seconds))


if __name__ == "__main__":
    main()
