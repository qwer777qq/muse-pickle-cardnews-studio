"""Long-form video: split a long story into blocks an app can make in one go, then join them.

python video/longform.py plan 2 --topic "강릉 하루 여행" --minutes 3 --model muse-2.0 --out trip
python video/longform.py join trip --out trip/final.mp4

plan writes one prompt file per block (01.txt, 02.txt ...) plus plan.json. You make each block in
the app by hand and save it as 01.mp4, 02.mp4 ... in the same folder. join checks and connects them,
keeping each clip's own sound. This calls no app or API and contains no third-party model code.
Limits and credit prices in model_profiles.json were read from the app screen on the date noted there.
"""
import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from video import motion, shotplan  # noqa: E402
from video.reverse import probe, run  # noqa: E402

PROFILES = Path(__file__).with_name("model_profiles.json")
CHAPTERS = ["시작: 오늘 보여 줄 결과를 먼저", "준비: 장소와 필요한 것", "진행: 직접 해 보는 과정",
            "막힌 곳: 어려웠던 점과 해결", "결과: 달라진 모습", "마무리: 정리와 인사"]


def profiles():
    return json.loads(PROFILES.read_text(encoding="utf-8"))["models"]


def split(total, longest, shortest, shot):
    """Block lengths in whole shots: none longer than the app allows, none shorter than its minimum."""
    per_block = longest // shot
    if per_block < 1:
        raise ValueError("컷 길이가 앱의 최대 길이보다 깁니다.")
    shots = max(1, round(total / shot))
    count = math.ceil(shots / per_block)
    base, extra = divmod(shots, count)
    blocks = [(base + (i < extra)) * shot for i in range(count)]
    if min(blocks) < shortest:
        raise ValueError(f"이 앱은 {shortest}초보다 짧게 만들 수 없습니다.")
    return blocks


def chapter(index, count):
    if count == 1:
        return CHAPTERS[0]
    return CHAPTERS[round(index * (len(CHAPTERS) - 1) / (count - 1))]


def plan(number, topic="", minutes=3.0, model="muse-2.0", shot_seconds=5, ratio="16:9", character="", wardrobe="",
         product="", max_block=None):
    if ratio not in ("16:9", "9:16"):
        raise ValueError("비율은 16:9 또는 9:16입니다.")
    if minutes <= 0 or shot_seconds < 1:
        raise ValueError("길이는 0보다 커야 합니다.")
    known = profiles()
    if model not in known:
        raise ValueError(f"모델은 {', '.join(known)} 중 하나입니다.")
    m = known[model]
    engine, c = shotplan.category(number)
    anc = shotplan.anchors(c, engine, topic, character=character, wardrobe=wardrobe)
    anc["product"] = product  # only when a real product photo is attached
    lengths = split(round(minutes * 60), min(m["max_seconds"], max_block or m["max_seconds"]), m["min_seconds"], shot_seconds)
    story = [c["scene"]] + list(c["flow"])
    details = [d.strip() for d in c["detail"].split(",") if d.strip()]
    order, blocks, start, told, shown = ["wide", "medium", "close"], [], 0, 0, 0
    for b, seconds in enumerate(lengths):
        n = seconds // shot_seconds
        sizes = [order[i % 3] for i in range(n)]
        # close-ups here show objects, so move toward the object and not toward a face
        cams = ["dolly_in" if size == "close" else cam for size, cam in zip(sizes, shotplan.cameras(c, sizes))]
        title = chapter(b, len(lengths))
        lines = [f"{'가로' if ratio == '16:9' else '세로'} {ratio} 실사 영상, {seconds}초, {n}컷. "
                 f"전체 {len(lengths)}개 중 {b + 1}번째.",
                 f"주제: {topic or '(여기에 입력)'}. 이번 부분: {title}.",
                 f"장소: {c['place']}. 조명: {c['light']}.", shotplan.fixed(anc)]
        if b:
            lines.append("첨부한 앞 영상의 마지막 장면과 같은 인물·옷·장소·빛으로 이어서 시작해.")
        for i in range(n):
            p = motion.get(cams[i])
            if sizes[i] == "close" and details:
                action, shown = details[shown % len(details)], shown + 1
            else:
                action, told = story[told % len(story)], told + 1
            lines.append(f"[{i * shot_seconds}-{(i + 1) * shot_seconds}초] {shotplan.SIZES[sizes[i]][0]}, "
                         f"{action}, 카메라 {p['ko']}({p['prompt']}).")
        lines += ["적힌 초에 맞춰 컷마다 딱 끊어 전환. 화면 글자 없음.", engine["quality"], engine["people"],
                  "확인하지 않은 가격·효과·수익·후기는 넣지 마."]
        blocks.append({"no": b + 1, "start": start, "seconds": seconds, "shots": n, "chapter": title,
                       "prompt": "\n".join(lines)})
        start += seconds
    price = m.get("credits_per_second")
    return {"category": number, "name": c["name"], "topic": topic, "model": model, "ratio": ratio, "seconds": start,
            "anchors": anc, "blocks": blocks, "estimated_credits": round(price * start, 1) if price else None,
            "price_checked": m.get("checked")}


def write(result, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)  # never overwrite an earlier plan
    (folder / "plan.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    for b in result["blocks"]:
        (folder / f"{b['no']:02}.txt").write_text(b["prompt"] + "\n", encoding="utf-8-sig")
    return folder


def join(folder, out, tolerance=1.0):
    """Join 01.mp4, 02.mp4 ... in plan order. Missing or wrong-length clips stop the job."""
    folder, out = Path(folder), Path(out)
    planned = json.loads((folder / "plan.json").read_text(encoding="utf-8"))
    w, h = (1920, 1080) if planned["ratio"] == "16:9" else (1080, 1920)
    clips, problems = [], []
    for b in planned["blocks"]:
        clip = folder / f"{b['no']:02}.mp4"
        if not clip.exists():
            problems.append(f"{clip.name} 없음")
            continue
        info = probe(clip)
        if abs(info["duration"] - b["seconds"]) > tolerance:
            problems.append(f"{clip.name} 길이 {info['duration']:.1f}초 (계획 {b['seconds']}초)")
        clips.append((clip, info))
    if problems:
        raise ValueError("; ".join(problems))
    args, chain, pads = ["ffmpeg", "-v", "error", "-n"], "", ""
    for i, (clip, info) in enumerate(clips):
        d = info["duration"]
        args += ["-i", str(clip)]
        chain += (f"[{i}:v]trim=duration={d:.3f},setpts=PTS-STARTPTS,scale={w}:{h}:force_original_aspect_ratio=increase:"
                  f"flags=lanczos:out_color_matrix=bt709:out_range=tv,crop={w}:{h},fps=30,setsar=1,format=yuv420p[v{i}];")
        source = f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,apad," if info["audio"] else \
            "anullsrc=r=48000:cl=stereo,"
        # 40 ms fades remove the click where two different room sounds meet
        chain += (f"{source}atrim=duration={d:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.04,"
                  f"afade=t=out:st={max(0, d - 0.04):.3f}:d=0.04[a{i}];")
        pads += f"[v{i}][a{i}]"
    chain += f"{pads}concat=n={len(clips)}:v=1:a=1[v][a]"
    run(args + ["-filter_complex", chain, "-map", "[v]", "-map", "[a]", "-c:a", "aac", "-b:a", "192k",
                "-crf", "16", "-preset", "medium", *motion.ENCODE, str(out)])
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("plan")
    a.add_argument("category", type=int, help="1~32")
    a.add_argument("--topic", default="")
    a.add_argument("--minutes", type=float, default=3)
    a.add_argument("--model", default="muse-2.0", choices=list(profiles()))
    a.add_argument("--shot-seconds", type=int, default=5)
    a.add_argument("--max-block", type=int, help="한 번에 만들 최대 초. 10~15로 줄이면 컷 시점이 덜 밀림")
    a.add_argument("--ratio", default="16:9", choices=["16:9", "9:16"])
    a.add_argument("--character", default="", help="인물 설명 (가상 인물, 본인, 동의받은 사람)")
    a.add_argument("--wardrobe", default="")
    a.add_argument("--product", default="", help="제품 설명 (제품 사진을 첨부할 때만)")
    a.add_argument("--out", required=True)
    j = sub.add_parser("join")
    j.add_argument("folder")
    j.add_argument("--out", required=True)
    o = p.parse_args()
    if o.command == "join":
        print(join(o.folder, o.out))
        return
    result = plan(o.category, o.topic, o.minutes, o.model, o.shot_seconds, o.ratio, o.character, o.wardrobe,
                  o.product, o.max_block)
    write(result, o.out)
    print(f"{o.out}: {len(result['blocks'])}개, {result['seconds']}초, "
          f"예상 {result['estimated_credits']}크레딧 ({result['price_checked']} 화면 기준)")


if __name__ == "__main__":
    main()
