"""Local media effects. No network downloads, model calls or shell interpolation."""
import hashlib
import json
import re
import subprocess
from fractions import Fraction
from pathlib import Path


# @effect
def run(args, binary=False, cwd=None, timeout=600):
    result = subprocess.run([str(a) for a in args], capture_output=True, timeout=timeout, cwd=cwd)
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", "replace")[-2000:])
    return result.stdout if binary else result.stdout.decode("utf-8", "replace")


# @effect
def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


# @effect
def probe(path):
    data = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path]))
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    if not video:
        raise ValueError("No video stream")
    rotation = sum(float(s.get("rotation", 0)) for s in video.get("side_data_list", []))
    rotation += float(video.get("tags", {}).get("rotate", 0))
    width, height = video["width"], video["height"]
    if round(rotation) % 180:
        width, height = height, width
    audio = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    return {"width": width, "height": height, "duration": float(data["format"]["duration"]),
            "fps": float(Fraction(video.get("avg_frame_rate", "0/1"))), "audio": audio is not None,
            "audio_duration": float(audio["duration"]) if audio and "duration" in audio else None}


# @pure
def render_command(job, timing, picture, source, target, generated):
    o, a = job["output"], job["audio"]
    args = ["ffmpeg", "-hide_banner", "-v", "error", "-n", "-i", str(picture)]
    start = 0 if generated else timing["source_start"]
    vf = (f"[0:v:0]trim=start={start}:duration={timing['picture_seconds']},"
          f"setpts=(PTS-STARTPTS)/{o['speed']},fps={o['fps']},"
          f"scale={o['width']}:{o['height']}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos,"
          f"pad={o['width']}:{o['height']}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p[v]")
    chain = vf
    if a["mode"] != "none":
        if a["mode"] == "source":
            args += ["-i", str(source)]
            af = f"[1:a:0]atrim=start={timing['source_start']}:end={timing['source_end']},asetpts=PTS-STARTPTS"
        else:
            af = f"[0:a:0]atrim=start={start}:duration={timing['picture_seconds']},asetpts=PTS-STARTPTS"
        offset = a["offset_seconds"]
        if offset > 0:
            af += f",adelay={offset * 1000:.3f}:all=1"
        elif offset < 0:
            af += f",atrim=start={-offset},asetpts=PTS-STARTPTS"
        duration = timing["duration"]
        fade_in, fade_out = min(a["fade_in"], duration / 2), min(a["fade_out"], duration / 2)
        af += f",atempo={o['speed']},volume={a['gain']},apad,atrim=duration={duration}"
        if fade_in:
            af += f",afade=t=in:d={fade_in}"
        if fade_out:
            af += f",afade=t=out:st={duration - fade_out}:d={fade_out}"
        chain += ";" + af + "[a]"
    args += ["-filter_complex", chain, "-map", "[v]"]
    if a["mode"] != "none":
        args += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    else:
        args += ["-an"]
    return args + ["-t", str(timing["duration"]), "-c:v", "libx264", "-preset", "medium", "-crf", "17",
                   "-map_metadata", "-1", "-movflags", "+faststart", str(target)]


# @effect
def audio_levels(path):
    # Native-channel astats streams inside FFmpeg: a two-hour lecture must not
    # allocate its complete PCM in Python, nor remix channels and hide peaks.
    result = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn",
                             "-af", "astats=metadata=0:reset=0", "-f", "null", "-"],
                            capture_output=True, timeout=3600)
    log = result.stderr.decode("utf-8", "replace")
    if result.returncode or "Overall" not in log:
        raise RuntimeError("Audio measurement failed: " + log[-1000:])
    overall = log.rsplit("Overall", 1)[1]
    def metric(label):
        match = re.search(re.escape(label) + r":\s*([^\s]+)", overall)
        if not match:
            raise ValueError("Missing audio statistic: " + label)
        return float(match.group(1))
    if metric("Number of NaNs") or metric("Number of Infs"):
        raise ValueError("Non-finite audio sample")
    peak_db, rms_db = metric("Peak level dB"), metric("RMS level dB")
    return {"sample_peak": 10 ** (peak_db / 20), "rms": 10 ** (rms_db / 20),
            "samples": int(metric("Number of samples")), "sample_count_scope": "per_channel",
            "measurement": "native_channel_streaming_astats", "direct_listening": False}


# @effect
def technical_qa(path, job, timing, out):
    info = probe(path)
    run(["ffmpeg", "-v", "error", "-xerror", "-i", path, "-f", "null", "-"], timeout=3600)
    o = job["output"]
    checks = {
        "full_decode": True, "dimensions": (info["width"], info["height"]) == (o["width"], o["height"]),
        "fps": abs(info["fps"] - o["fps"]) < 0.01,
        "duration": abs(info["duration"] - timing["duration"]) <= 1 / o["fps"] + 0.06,
        "audio_presence": info["audio"] == (job["audio"]["mode"] != "none"),
    }
    levels = audio_levels(path) if info["audio"] else None
    if levels:
        checks["audio_not_clipping"] = levels["sample_peak"] < 1.0
        checks["audio_samples_present"] = levels["samples"] > 0
    frames = []
    for i in range(5):
        time = max(0, (timing["duration"] - 1 / o["fps"]) * i / 4)
        name = f"frame-{i:02d}.jpg"
        run(["ffmpeg", "-v", "error", "-n", "-ss", str(time), "-i", path, "-frames:v", "1",
             "-vf", "scale=-2:640", out / name])
        frames.append({"time": time, "file": name})
    return {"passed": all(checks.values()), "checks": checks, "media": info, "audio": levels,
            "frames": frames, "human_review": "pending", "direct_listening": False}
