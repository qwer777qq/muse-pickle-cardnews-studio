"""Pure job validation, prompt construction, and timeline calculations."""
import math
import re
from copy import deepcopy


# @pure
def fields(value, allowed, name):
    if not isinstance(value, dict):
        raise ValueError(f"{name}: expected an object")
    extra = set(value) - set(allowed)
    if extra:
        raise ValueError(f"{name}: unknown fields: {', '.join(sorted(extra))}")


# @pure
def number(value, name, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name}: expected a finite number")
    if not low <= value <= high:
        raise ValueError(f"{name}: must be between {low} and {high}")
    return value


# @pure
def text(value, name, required=True):
    if not isinstance(value, str) or (required and not value.strip()):
        raise ValueError(f"{name}: expected non-empty text")
    if len(value) > 10000 or '\x00' in value:
        raise ValueError(f"{name}: text too long or contains a NUL")
    return value


# @pure
def template(mode="motion_edit", category=11):
    return {
        "version": 1, "id": "sample-motion", "mode": mode, "category": category,
        "intent": "한 번의 자연스러운 동작 뒤 균형 잡힌 마무리",
        "assets": {"source": "media/source.mp4", "identity": None, "motion": None},
        "range": {"start": 0, "end": None},
        "preserve": {"identity": True, "background": True, "wardrobe": True, "camera": True},
        "output": {"width": 1080, "height": 1920, "fps": 30, "speed": 1.08, "fit": "strict"},
        "audio": {"mode": "source", "offset_seconds": 0, "gain": 1.0, "fade_in": 0.03, "fade_out": 0.15},
        "generation": {"provider": "manual", "model": "user-selected", "credit_budget": None},
        "metadata": {"title": "", "description": "", "hashtags": [], "topic": "sports", "link": None},
        "benchmarks": [],
    }


# @pure
def validate(raw):
    fields(raw, template(), "job")
    if type(raw.get("version")) is not int or raw["version"] != 1:
        raise ValueError("version must be 1")
    d = template()
    for key, value in raw.items():
        if isinstance(d.get(key), dict):
            fields(value, d[key], key)
            d[key].update(deepcopy(value))
        else:
            d[key] = deepcopy(value)
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", text(d["id"], "id")):
        raise ValueError("id: use 1-64 ASCII letters, digits, hyphens or underscores")
    if d["mode"] not in ("motion_edit", "source_clip"):
        raise ValueError("mode: motion_edit or source_clip")
    if type(d["category"]) is not int or not 1 <= d["category"] <= 32:
        raise ValueError("category: integer 1..32")
    text(d["intent"], "intent")
    text(d["assets"]["source"], "assets.source")
    for key in ("identity", "motion"):
        if d["assets"][key] is not None:
            text(d["assets"][key], f"assets.{key}")
    start = number(d["range"]["start"], "range.start", 0, 86400)
    end = d["range"]["end"]
    if end is not None and number(end, "range.end", 0, 86400) <= start:
        raise ValueError("range.end must be after range.start")
    if any(type(v) is not bool for v in d["preserve"].values()):
        raise ValueError("preserve flags must be booleans")
    o = d["output"]
    for key in ("width", "height"):
        if type(o[key]) is not int or not 64 <= o[key] <= 4096 or o[key] % 2:
            raise ValueError(f"output.{key}: even integer 64..4096")
    if type(o["fps"]) is not int or not 1 <= o["fps"] <= 60:
        raise ValueError("output.fps: integer 1..60")
    number(o["speed"], "output.speed", 0.5, 2.0)
    if o["fit"] not in ("strict", "contain"):
        raise ValueError("output.fit: strict or contain (never automatic crop)")
    a = d["audio"]
    if a["mode"] not in ("source", "generated", "none"):
        raise ValueError("audio.mode: source, generated or none")
    number(a["offset_seconds"], "audio.offset_seconds", -60, 60)
    number(a["gain"], "audio.gain", 0.01, 4)
    for key in ("fade_in", "fade_out"):
        number(a[key], f"audio.{key}", 0, 5)
    for key in ("provider", "model"):
        text(d["generation"][key], f"generation.{key}")
    if d["generation"]["credit_budget"] is not None:
        number(d["generation"]["credit_budget"], "generation.credit_budget", 0, 1000000)
    m = d["metadata"]
    for key in ("title", "description", "topic"):
        text(m[key], f"metadata.{key}", required=False)
    if not isinstance(m["hashtags"], list) or not all(isinstance(t, str) for t in m["hashtags"]):
        raise ValueError("metadata.hashtags must be a list of strings")
    if m["link"] is not None:
        text(m["link"], "metadata.link")
        if not m["link"].startswith("https://"):
            raise ValueError("metadata.link must be HTTPS or null")
    if not isinstance(d["benchmarks"], list):
        raise ValueError("benchmarks must be a list")
    for b in d["benchmarks"]:
        fields(b, ("url", "metric", "value", "observed_at", "scope", "finding"), "benchmark")
        for key in ("url", "metric", "observed_at", "scope", "finding"):
            text(b.get(key), f"benchmark.{key}")
        if b.get("value") is not None:
            number(b["value"], "benchmark.value", 0, 1e15)
        if b["scope"] not in ("metadata_only", "frames_reviewed", "full_video_reviewed"):
            raise ValueError("benchmark.scope: specify actual observation scope")
    return d


# @pure
def generation_prompt(job):
    fixed = [name for name, keep in job["preserve"].items() if keep]
    o = job["output"]
    return "\n".join([
        "Use the supplied identity image and original scene as visual anchors.",
        "Keep unchanged: " + ", ".join(fixed) + ".",
        "Use the motion reference only for movement and timing, not its person's identity, clothing or background.",
        "Requested action: " + job["intent"],
        f"Frame: {o['width']}x{o['height']}. Keep the original framing; no automatic zoom, crop or new camera angle.",
        "One continuous action, then a natural finish. Realistic anatomy and natural motion blur.",
        "Do not generate text, logos, speech or music. Do not invent evidence or performance results.",
        f"Generate at normal speed. The local finishing step applies {o['speed']}x exactly once.",
        "A prompt is a request, not a guarantee: compare the complete output with the supplied originals.",
    ])


# @pure
def timeline(job, source_duration, picture_duration=None):
    start = job["range"]["start"]
    end = job["range"]["end"] if job["range"]["end"] is not None else source_duration
    if start >= source_duration or end > source_duration + 0.001:
        raise ValueError("source range exceeds the source duration")
    picture = picture_duration if picture_duration is not None else end - start
    number(picture, "picture duration", 0.1, 180)
    duration = math.floor(picture / job["output"]["speed"] * job["output"]["fps"] + 1e-6) / job["output"]["fps"]
    if duration < 0.1:
        raise ValueError("output is shorter than 0.1 seconds")
    return {"source_start": start, "source_end": end, "picture_seconds": picture,
            "duration": duration, "audio_offset_output": job["audio"]["offset_seconds"] / job["output"]["speed"]}
