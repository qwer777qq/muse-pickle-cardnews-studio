"""Filesystem orchestration; hosted generation remains an explicit external boundary."""
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from . import media, spec


# @effect
def save(path, value):
    path = Path(path)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(path)


# @effect
def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


# @effect
def local_file(base, value):
    if "://" in value:
        raise ValueError("Use a supplied local file, not a download URL")
    path = (base / value).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Missing local asset: {path}")
    return path


# @effect
def load_job(path):
    path = Path(path).resolve()
    job = spec.validate(read(path))
    assets = {k: local_file(path.parent, v) for k, v in job["assets"].items() if v is not None}
    fingerprints = {k: media.sha256(v) for k, v in assets.items()}
    encoded = json.dumps({"job": job, "assets": fingerprints}, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return job, assets, fingerprints, hashlib.sha256(encoded).hexdigest()


# @effect
def prepare(job_path, out):
    job, assets, hashes, fingerprint = load_job(job_path)
    info = media.probe(assets["source"])
    timing = spec.timeline(job, info["duration"])
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    clip = out / "source-clip.mp4"
    media.run(["ffmpeg", "-v", "error", "-n", "-i", assets["source"], "-ss", str(timing["source_start"]),
               "-t", str(timing["source_end"] - timing["source_start"]), "-map", "0:v:0", "-map", "0:a:0?",
               "-c:v", "libx264", "-crf", "17", "-c:a", "aac", "-map_metadata", "-1", str(clip)])
    media.run(["ffmpeg", "-v", "error", "-n", "-i", clip, "-frames:v", "1", out / "first-frame.png"])
    request = {
        "version": 1, "job_fingerprint": fingerprint, "job": job, "input_hashes": hashes,
        "assets": {k: str(v) for k, v in assets.items()}, "prepared_clip": str(clip),
        "identity_frame": str(assets.get("identity", out / "first-frame.png")),
        "prompt": spec.generation_prompt(job),
        "generation_state": "not_submitted", "cost_incurred_by_this_command": 0,
        "adapter": "manual_file_receipt", "automatic_hosted_generation": False,
        "benchmark_limit": "User-supplied evidence; this command performs no search and invents no metrics",
    }
    save(out / "request.json", request)
    (out / "prompt.txt").write_text(request["prompt"], encoding="utf-8")
    return out / "request.json"


# @effect
def register_result(job_path, clip, out, provider, model, job_id, credits=None):
    job, _, _, fingerprint = load_job(job_path)
    if job["mode"] != "motion_edit":
        raise ValueError("A generated result is only used in motion_edit mode")
    for name, value in (("provider", provider), ("model", model), ("job_id", job_id)):
        spec.text(value, name)
    if credits is not None:
        spec.number(credits, "credits", 0, 1000000)
    out = Path(out).resolve()
    if out.exists():
        raise FileExistsError(out)
    clip = Path(clip).resolve()
    info = media.probe(clip)
    receipt = {"version": 1, "status": "completed", "job_fingerprint": fingerprint,
               "file": str(clip), "sha256": media.sha256(clip), "provider": provider, "model": model,
               "job_id": job_id, "credits": credits, "media": info,
               "recorded_at": datetime.now(timezone.utc).isoformat(),
               "origin": "operator_imported_receipt_not_provider_api_verification"}
    out.parent.mkdir(parents=True, exist_ok=True)
    save(out, receipt)
    return out


# @effect
def finish(job_path, out, receipt_path=None):
    job, assets, hashes, fingerprint = load_job(job_path)
    source = assets["source"]
    source_info = media.probe(source)
    generated = job["mode"] == "motion_edit"
    receipt = None
    if generated:
        if not receipt_path:
            raise ValueError("motion_edit requires --result (a completed local generation receipt)")
        receipt = read(receipt_path)
        if receipt.get("version") != 1 or receipt.get("status") != "completed":
            raise ValueError("Result must be a completed version 1 receipt")
        if receipt.get("job_fingerprint") != fingerprint:
            raise ValueError("Job or input assets changed; register a result for the current job")
        picture = local_file(Path(receipt_path).resolve().parent, receipt["file"])
        if media.sha256(picture) != receipt.get("sha256"):
            raise ValueError("Generated file changed after registration")
    else:
        if receipt_path:
            raise ValueError("source_clip does not accept a generated result")
        picture = source
    info = media.probe(picture)
    o, a = job["output"], job["audio"]
    if o["fit"] == "strict" and abs((info["width"] / info["height"]) / (o["width"] / o["height"]) - 1) > 0.01:
        raise ValueError("Aspect ratio mismatch: obtain the intended framing or explicitly choose contain")
    audio_info = source_info if a["mode"] == "source" else info
    if a["mode"] != "none" and not audio_info["audio"]:
        raise ValueError("Selected audio source has no audio track; choose none explicitly for a silent output")
    timing = spec.timeline(job, source_info["duration"], info["duration"] if generated else None)
    audio_length = timing["source_end"] - timing["source_start"] if a["mode"] == "source" else timing["picture_seconds"]
    if a["mode"] != "none" and not -audio_length < a["offset_seconds"] < timing["picture_seconds"]:
        raise ValueError("Audio offset moves the entire recording outside the output")
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    target = out / "final.mp4"
    report = {"version": 1, "status": "rendering", "job": job, "job_fingerprint": fingerprint,
              "input_hashes": hashes, "generation_receipt": receipt, "timing": timing,
              "published": False, "automatic_generation": False, "cost_incurred_by_this_command": 0}
    save(out / "manifest.json", report)
    try:
        command = media.render_command(job, timing, picture, source, target, generated)
        save(out / "ffmpeg-command.json", command)
        media.run(command)
        qa = media.technical_qa(target, job, timing, out)
        media.run(["ffmpeg", "-v", "error", "-n", "-i", target, "-frames:v", "1", out / "cover.png"])
        report.update(status="awaiting_review" if qa["passed"] else "qa_failed", qa=qa,
                      file="final.mp4", sha256=media.sha256(target))
        budget = job["generation"]["credit_budget"]
        report["budget_exceeded"] = bool(receipt and budget is not None and receipt.get("credits") is not None
                                          and receipt["credits"] > budget)
        m = job["metadata"]
        lines = [m["title"], "", m["description"], "", " ".join(m["hashtags"])]
        if m["link"]:
            lines += ["", m["link"]]
        (out / "caption.txt").write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
        save(out / "manifest.json", report)
        if not qa["passed"]:
            raise ValueError("Technical QA failed; inspect manifest.json before a new revision")
    except Exception as error:
        if report["status"] == "rendering":
            report.update(status="failed", error=str(error))
        save(out / "manifest.json", report)
        raise
    return target


# @effect
def review(folder, reviewer, visual, audio, notes):
    folder = Path(folder).resolve()
    report = read(folder / "manifest.json")
    spec.text(reviewer, "reviewer")
    spec.text(notes, "notes")
    if visual not in ("pass", "fail") or audio not in ("pass", "fail", "not_applicable"):
        raise ValueError("Invalid review choice")
    if not report.get("qa", {}).get("passed") or report["status"] not in ("awaiting_review", "review_rejected", "ready"):
        raise ValueError("Technical QA must pass before recording review")
    if media.sha256(folder / "final.mp4") != report["sha256"]:
        raise ValueError("Final file changed; render and verify a new version")
    has_audio = report["qa"]["media"]["audio"]
    if has_audio == (audio == "not_applicable"):
        raise ValueError("Use pass/fail after listening to audio; use not_applicable only for a silent clip")
    report["review"] = {"reviewer": reviewer, "visual": visual, "audio": audio, "notes": notes,
                        "sha256": report["sha256"], "recorded_at": datetime.now(timezone.utc).isoformat()}
    report["status"] = "ready" if visual == "pass" and audio != "fail" else "review_rejected"
    report["qa"]["human_review"] = "operator_attested"
    report["qa"]["direct_listening"] = has_audio
    save(folder / "manifest.json", report)
    return report["status"]
