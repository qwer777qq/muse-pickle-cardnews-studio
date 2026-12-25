"""Camera moves for generative apps (prompt text) and for local ffmpeg emulation.

python video/motion.py photo.jpg dolly_in out.mp4 --seconds 5
python video/motion.py clip.mp4 handheld out.mp4
python video/motion.py photo.jpg - out.mp4 --parallax      # two-layer loop
python video/motion.py --list

Local emulation moves a 2D picture: it zooms, pans and rolls a still or a clip.
It does not create new angles, hidden sides or depth the way a video model does.
Every move is computed per frame with sub-pixel accuracy (ffmpeg perspective,
cubic) on a supersampled canvas, then downscaled, so slow moves do not step.
"""
import argparse
import json
import math
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from video.reverse import probe, run  # noqa: E402

HERE = Path(__file__).resolve().parent
IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
EASES = {  # @ is progress 0..1; all curves start at 0 and end at 1 (pingpong returns to 0)
    "linear": "@",
    "inout": "(1-cos(PI*@))/2",
    "crash": "(1-pow(1-min(1,@/0.3),4))",
    "whip": "(1+tanh(10*(@-0.5))/tanh(5))/2",
    "pingpong": "(1-cos(2*PI*@))/2",
}
NAMESPACE = {"sin": math.sin, "cos": math.cos, "tanh": math.tanh, "pow": pow, "abs": abs,
             "min": min, "max": max, "PI": math.pi, "clip": lambda v, lo, hi: max(lo, min(hi, v))}
ENCODE = ["-c:v", "libx264", "-profile:v", "high", "-pix_fmt", "yuv420p", "-colorspace", "bt709",
          "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", "-movflags", "+faststart"]


def presets():
    return {p["id"]: p for p in json.loads((HERE / "motion_presets.json").read_text(encoding="utf-8"))["presets"]}


def get(preset):
    if isinstance(preset, dict):
        return preset
    found = presets().get(preset)
    if not found:
        raise ValueError(f"카메라 움직임 '{preset}'이 없습니다. 목록: {', '.join(presets())}")
    return found


def prompt_for(preset):
    return get(preset)["prompt"]


def frames(fps, seconds):
    return max(2, round(fps * seconds))


def expressions(preset, fps, seconds, loop=False, focus=None):
    """Per-frame expressions in ffmpeg syntax; FRAME is the frame index.

    The same strings are evaluated in Python by `params`, so the tests check what ffmpeg runs."""
    local = dict(get(preset)["local"])
    n = frames(fps, seconds)
    if focus:  # end the move on a chosen point, e.g. a face at (0.5, 0.3)
        local["cx"] = [local.get("cx", [0.5, 0.5])[0], focus[0]]
        local["cy"] = [local.get("cy", [0.5, 0.5])[0], focus[1]]
    ease = EASES["pingpong" if loop else local.get("ease", "linear")]
    progress = f"(FRAME/{n})" if loop else f"min(1,FRAME/{n - 1})"
    e = ease.replace("@", progress)

    def hz(f):  # whole cycles per clip when looping, so the last frame meets the first
        return max(1, round(f * seconds)) / seconds if loop else f

    def lerp(key, default):
        a, b = local.get(key, [default, default])
        return f"({a})" if a == b else f"({a}+({b - a})*{e})"

    s = f"(FRAME/{fps})"
    shake, (sway, sway_hz) = local.get("shake", 0), local.get("sway", [0, 1])
    dx = dy = ""
    if shake:
        dx = (f"+{shake}*(sin(2*PI*{hz(0.9):.4f}*{s})+0.5*sin(2*PI*{hz(2.3):.4f}*{s}+1))/1.5")
        dy = (f"+{shake}*(sin(2*PI*{hz(1.1):.4f}*{s}+2)+0.5*sin(2*PI*{hz(1.7):.4f}*{s}))/1.5")
    roll = lerp("roll", 0) + (f"+{sway}*sin(2*PI*{hz(sway_hz):.4f}*{s})" if sway else "")
    return {"zoom": lerp("zoom", 1), "cx": lerp("cx", 0.5) + dx, "cy": lerp("cy", 0.5) + dy, "roll": roll,
            "frames": n}


def evaluate(expr, frame, w=1080, h=1920):
    return eval(expr.replace("FRAME", str(frame)), {"__builtins__": {}}, {**NAMESPACE, "W": w, "H": h})


def params(preset, fps, seconds, loop=False, focus=None):
    """Raw (zoom, cx, cy, roll_degrees) for every frame, before the edge guard."""
    ex = expressions(preset, fps, seconds, loop, focus)
    return [tuple(evaluate(ex[k], i) for k in ("zoom", "cx", "cy", "roll")) for i in range(ex["frames"])]


def corners(zoom, cx, cy, roll, w, h):
    """Source points that become the top-left, top-right, bottom-left, bottom-right of the frame."""
    a, hw, hh = math.radians(roll), w / (2 * zoom), h / (2 * zoom)
    c, s, x, y = math.cos(a), math.sin(a), cx * w, cy * h
    return [(x + dx * c - dy * s, y + dx * s + dy * c) for dx, dy in ((-hw, -hh), (hw, -hh), (-hw, hh), (hw, hh))]


def perspective(zoom, cx, cy, roll, w, h):
    """ffmpeg perspective filter for a rotated, zoomed window.

    Guards so the window never leaves the picture: zoom is raised to cover the roll and the
    centre is clamped. The presets are tested to stay inside without needing the guard."""
    if roll == "(0)":  # no roll: a plain zoom window, shorter expressions
        z = zoom
        x, y = f"(clip({cx},1/(2*{z}),1-1/(2*{z}))*W)", f"(clip({cy},1/(2*{z}),1-1/(2*{z}))*H)"
        hw, hh = f"(W/(2*{z}))", f"(H/(2*{z}))"
        pts = [f"{x}{dx}{hw}" if i % 2 == 0 else f"{y}{dy}{hh}"
               for dx, dy in (("-", "-"), ("+", "-"), ("-", "+"), ("+", "+")) for i in range(2)]
    else:
        a = f"(({roll})*PI/180)"
        ca, sa = f"abs(cos({a}))", f"abs(sin({a}))"
        z = f"max({zoom},max({ca}+{h / w:.6f}*{sa},{ca}+{w / h:.6f}*{sa}))"
        ex, ey = f"(({ca}+{h / w:.6f}*{sa})/(2*{z}))", f"(({ca}+{w / h:.6f}*{sa})/(2*{z}))"
        x, y = f"(clip({cx},{ex},1-{ex})*W)", f"(clip({cy},{ey},1-{ey})*H)"
        hw, hh = f"(W/(2*{z}))", f"(H/(2*{z}))"
        pts = []
        for dx, dy in (("-", "-"), ("+", "-"), ("-", "+"), ("+", "+")):
            pts.append(f"{x}{dx}{hw}*cos({a}){'+' if dy == '-' else '-'}{hh}*sin({a})")
            pts.append(f"{y}{dx}{hw}*sin({a}){dy}{hh}*cos({a})")
    names = ("x0", "y0", "x1", "y1", "x2", "y2", "x3", "y3")
    opts = ":".join(f"{k}='{v.replace('FRAME', 'in')}'" for k, v in zip(names, pts))
    return f"perspective={opts}:interpolation=cubic:eval=frame"


def even(v):
    return max(2, int(round(v / 2)) * 2)


def ffmpeg_filter(preset, w, h, fps, seconds, supersample=2, loop=False, focus=None, still=True):
    """Filter chain: any input -> w x h, fps, `seconds` long, with the camera move."""
    p, sw, sh = get(preset), even(w * supersample), even(h * supersample)
    ex = expressions(p, fps, seconds, loop, focus)
    head = "" if still else f"setpts=PTS/{p['local'].get('speed', 1)},fps={fps},"
    cover = (f"scale={sw}:{sh}:force_original_aspect_ratio=increase:flags=lanczos:out_color_matrix=bt709"
             f":out_range=tv,crop={sw}:{sh},setsar=1,format=yuv420p")
    hold = f",loop=loop={ex['frames'] - 1}:size=1:start=0,setpts=N/{fps}/TB,fps={fps}" if still else ""
    tail = ",tmix=frames=3:weights='1 2 1'" if p["local"].get("blur") else ""
    return (f"{head}{cover}{hold},{perspective(ex['zoom'], ex['cx'], ex['cy'], ex['roll'], sw, sh)},"
            f"scale={even(w)}:{even(h)}:flags=lanczos,setsar=1{tail},format=yuv420p")


def is_image(path):
    return Path(path).suffix.lower() in IMAGES


def render(src, preset, out, seconds=5, w=1080, h=1920, fps=30, supersample=2, loop=False, focus=None,
           crf=16, speed="slow"):
    """Animate a still (image to video without a model) or re-shoot a clip with a camera move."""
    still = is_image(src)
    n = frames(fps, seconds)
    args = ["ffmpeg", "-v", "error", "-y"] + (["-i", str(src)] if still else ["-stream_loop", "-1", "-i", str(src)])
    run(args + ["-vf", ffmpeg_filter(preset, w, h, fps, seconds, supersample, loop, focus, still),
                "-frames:v", str(n), "-an", "-r", str(fps), "-crf", str(crf), "-preset", speed, *ENCODE, str(out)])
    return Path(out)


def parallax_filter(w, h, fps, seconds, supersample=2, strength=0.025):
    """Two layers from one still: a blurred, dimmed background drifting one way and a sharp card
    drifting the other way. Every motion is one full sine cycle, so the clip loops seamlessly."""
    sw, sh, n = even(w * supersample), even(h * supersample), frames(fps, seconds)
    cw, ch = even(sw * 0.84), even(sh * 0.84)
    wave = f"sin(2*PI*FRAME/{n})"
    bg = perspective("1.12", f"(0.5+{strength}*{wave})", "0.5", "0", sw, sh)
    fg = perspective("1.06", f"(0.5-{strength * 0.8}*{wave})", "0.5", "0", cw, ch)
    return (f"scale={sw}:{sh}:force_original_aspect_ratio=increase:flags=lanczos:out_color_matrix=bt709:out_range=tv,"
            f"crop={sw}:{sh},setsar=1,format=yuv420p,loop=loop={n - 1}:size=1:start=0,setpts=N/{fps}/TB,fps={fps},"
            f"split[a][b];[a]{bg},gblur=sigma={sw / 70:.1f},eq=brightness=-0.07:saturation=0.9[bg];"
            f"[b]scale={cw}:{ch}:flags=lanczos,{fg}[fg];"
            f"[bg][fg]overlay=x='(W-w)/2-{sw * strength:.2f}*sin(2*PI*n/{n})':y='(H-h)/2':eval=frame,"
            f"scale={even(w)}:{even(h)}:flags=lanczos,setsar=1,format=yuv420p")


def render_parallax(image, out, seconds=5, w=1080, h=1920, fps=30, supersample=2, strength=0.025, crf=16,
                    speed="slow"):
    if not is_image(image):
        raise ValueError("시차 효과는 사진에만 씁니다.")
    run(["ffmpeg", "-v", "error", "-y", "-i", str(image), "-filter_complex",
         parallax_filter(w, h, fps, seconds, supersample, strength), "-frames:v", str(frames(fps, seconds)),
         "-an", "-r", str(fps), "-crf", str(crf), "-preset", speed, *ENCODE, str(out)])
    return Path(out)


def contact_sheet(clip, target, columns=5, height=384):
    """Frames at 0, 25, 50, 75 and 100% side by side, for checking a move by eye."""
    info = probe(clip)
    times = [min(info["duration"] - 0.05, info["duration"] * i / (columns - 1)) for i in range(columns)]
    with tempfile.TemporaryDirectory() as tmp:
        shots = []
        for i, t in enumerate(times):
            p = Path(tmp) / f"{i}.png"
            run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(clip), "-frames:v", "1",
                 "-vf", f"scale=-2:{height}", str(p)])
            shots.append(p)
        args = ["ffmpeg", "-v", "error", "-y"]
        for p in shots:
            args += ["-i", str(p)]
        run(args + ["-filter_complex", "".join(f"[{i}:v]" for i in range(columns)) + f"hstack=inputs={columns}",
                    str(target)])
    return Path(target)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("source", nargs="?", help="사진 또는 영상")
    p.add_argument("preset", nargs="?", help="카메라 움직임 이름 (--list로 확인)")
    p.add_argument("out", nargs="?")
    p.add_argument("--seconds", type=float, default=5)
    p.add_argument("--size", default="1080x1920", help="가로x세로")
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--supersample", type=int, default=2, help="크게 계산 후 줄이는 배수 (1이면 빠름)")
    p.add_argument("--loop", action="store_true", help="끝 장면이 첫 장면으로 돌아오는 반복 영상")
    p.add_argument("--parallax", action="store_true", help="흐린 배경과 선명한 사진 두 겹 반복 영상 (사진만)")
    p.add_argument("--focus", help="움직임이 끝날 위치 x,y (0~1). 예: 0.5,0.3")
    p.add_argument("--list", action="store_true")
    a = p.parse_args()
    if a.list or not a.out:
        for k, v in presets().items():
            print(f"{k:15} {v['ko']:12} {v['prompt']}")
        return
    w, h = (int(v) for v in a.size.lower().split("x"))
    if a.parallax:
        print(render_parallax(a.source, a.out, a.seconds, w, h, a.fps, a.supersample))
        return
    focus = tuple(float(v) for v in a.focus.split(",")) if a.focus else None
    print(render(a.source, a.preset, a.out, a.seconds, w, h, a.fps, a.supersample, a.loop, focus))
    print("prompt:", prompt_for(a.preset))


if __name__ == "__main__":
    main()
