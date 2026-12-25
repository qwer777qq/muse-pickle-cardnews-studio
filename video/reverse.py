"""Turn a reference video you may use into a shot table and an editable prompt draft.

python video/reverse.py input.mp4 out_dir [--threshold 0.3]

Needs ffmpeg and ffprobe. Measures cuts, lengths and frame size; it cannot recover
the original prompt, model or seed. Fill in the [ ] fields after viewing the frames.
"""
import argparse
import json
import re
import subprocess
from pathlib import Path


def run(args):
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise RuntimeError(r.stderr[-600:])
    return r


def probe(path):
    d = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]).stdout)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    if not v:
        raise ValueError("영상 트랙이 없습니다.")
    num, den = (int(x) for x in v.get("avg_frame_rate", "0/1").split("/"))
    return {"width": v["width"], "height": v["height"], "duration": float(d["format"]["duration"]),
            "fps": num / den if den and num else None,
            "audio": any(s["codec_type"] == "audio" for s in d["streams"])}


def cut_times(path, threshold):
    err = run(["ffmpeg", "-hide_banner", "-i", str(path), "-an", "-vf",
               f"select='gt(scene,{threshold})',showinfo", "-f", "null", "-"]).stderr
    return [float(t) for t in re.findall(r"pts_time:([\d.]+)", err)]


def to_shots(cuts, duration, minimum=0.4):
    """Join cuts closer than `minimum` so flashes do not become shots."""
    edges = [0.0]
    for t in sorted(cuts):
        if t - edges[-1] >= minimum and duration - t >= minimum:
            edges.append(t)
    edges.append(duration)
    return [{"no": i, "start": round(a, 2), "end": round(b, 2), "seconds": round(b - a, 2)}
            for i, (a, b) in enumerate(zip(edges, edges[1:]), 1)]


def draft(info, shots):
    ratio = "세로 9:16" if info["height"] > info["width"] else "가로 16:9"
    rows = "\n".join(f"{s['start']}-{s['end']}초 [보이는 행동 하나] / 카메라 [고정·접근·따라가기] / 조명 [ ]" for s in shots)
    return (f"{ratio} 영상을 만들어 줘. 약 {info['duration']:.0f}초, {len(shots)}컷.\n내 주제: (여기에 입력)\n"
            f"인물: 가상 인물 또는 첨부한 본인·동의받은 사람\n{rows}\n"
            "원본의 인물·문구·로고·음악은 따라 하지 말고 컷 길이와 순서만 참고해.\n")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("video", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--threshold", type=float, default=0.3)
    a = p.parse_args()
    info = probe(a.video)
    shots = to_shots(cut_times(a.video, a.threshold), info["duration"])
    a.out.mkdir(parents=True, exist_ok=False)  # never overwrite an earlier analysis
    for s in shots:
        s["frame"] = f"shot-{s['no']:02d}.jpg"
        run(["ffmpeg", "-v", "error", "-ss", str((s["start"] + s["end"]) / 2), "-i", str(a.video),
             "-frames:v", "1", "-vf", "scale=-2:960", str(a.out / s["frame"])])
    report = {"info": info, "threshold": a.threshold, "shots": shots,
              "limits": "컷 길이만 측정. 원본 프롬프트·모델·시드는 알 수 없음"}
    (a.out / "shots.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    (a.out / "prompt.txt").write_text(draft(info, shots), encoding="utf-8")
    print(json.dumps({"shots": len(shots), "out": str(a.out)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
