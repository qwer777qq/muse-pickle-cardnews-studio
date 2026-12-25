"""Multi-shot plan: category + topic -> N shots with size, camera move, length, anchors, transitions.

python video/shotplan.py 5 --topic "무선 청소기" --shots 4 --seconds 5
python video/shotplan.py 5 --topic "무선 청소기" --json

Seedance 1.0 (arXiv 2506.09113) describes making several connected shots in one generation.
This module writes that plan as text: one multi-shot prompt for apps that take it, and
one prompt per shot for apps that make one clip at a time. It does not generate video.
"""
import argparse
import json
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from video import build, motion  # noqa: E402

SIZES = {"wide": ("와이드", "wide shot"), "medium": ("미디엄", "medium shot"), "close": ("클로즈업", "close-up")}
# words in categories.json "camera" -> preset, in the order they appear
KEYWORDS = [("틸트업", "tilt_up"), ("틸트 업", "tilt_up"), ("상승", "crane_up"), ("드론", "crane_up"),
            ("360", "orbit_right"), ("회전", "orbit_right"), ("돌리인", "dolly_in"), ("줌인", "dolly_in"),
            ("팔로우", "tracking"), ("핸드헬드", "handheld"), ("패닝", "pan_right"), ("고정", "static"),
            ("슬로모션", "bullet_time"), ("빠른", "whip_pan"), ("클로즈업", "push_in_face")]
DEFAULTS = {"close": ["push_in_face", "dolly_in"], "medium": ["orbit_right", "handheld", "dolly_in"],
            "wide": ["crane_up", "dolly_out", "pan_right"]}
TRANSITIONS = {"open": ("시작", "Open on"), "continuous": ("이어서", "Continue into"),
               "cut": ("컷", "Cut to"), "whip": ("휩 전환", "Whip transition to")}
STEP = {"wide": 0, "medium": 1, "close": 2}


def category(number):
    engine, cats = build.load()
    c = next((c for c in cats if c["no"] == number), None)
    if not c:
        raise ValueError("카테고리는 1~32입니다.")
    return engine, c


def beats(c, n):
    """Hook scene, story beats, and detail cut-aways when more shots are asked for."""
    flow = list(c["flow"])
    if n <= 1:
        return [c["scene"]]
    if n <= len(flow) + 1:
        return [c["scene"]] + flow[len(flow) - (n - 1):]
    details = [d.strip() for d in c["detail"].split(",") if d.strip()]
    extra = [f"디테일 컷: {details[i % len(details)]}" for i in range(n - 1 - len(flow))]
    return [c["scene"]] + flow[:-1] + extra + flow[-1:]


def sizes(n):
    """Open close (stops the scroll), end wide (place and payoff), alternate in between."""
    if n == 1:
        return ["close"]
    middle = ["medium" if i % 2 == 0 else "close" for i in range(n - 2)]
    return ["close"] + middle + ["wide"]


def cameras(c, shot_sizes, motion_id=None):
    if motion_id:
        motion.get(motion_id)
        return [motion_id] * len(shot_sizes)
    text = c["camera"]
    found = sorted({(text.find(k), p) for k, p in KEYWORDS if k in text})
    queue = [p for _, p in found]
    out = []
    for size in shot_sizes:
        options = ([queue.pop(0)] if queue else []) + DEFAULTS[size]
        out.append(next((p for p in options if not out or p != out[-1]), options[0]))
    return out


def transitions(shot_sizes, cams):
    out = ["open"]
    for i in range(1, len(shot_sizes)):
        if cams[i - 1] == "whip_pan":
            out.append("whip")
        elif abs(STEP[shot_sizes[i]] - STEP[shot_sizes[i - 1]]) <= 1:
            out.append("continuous")  # next shot starts on the previous last frame
        else:
            out.append("cut")  # wide <-> close: a new angle, same person and place
    return out


def anchors(c, engine, topic, seed=None, character="", wardrobe="", product=""):
    return {
        "character": character or f"{c['who']}. 모든 컷에서 같은 얼굴·머리·체형",
        "wardrobe": wardrobe or "첫 컷의 옷·액세서리를 끝까지 그대로",
        "product": product or (f"{topic}: 첨부한 제품 사진과 같은 모양·색·로고 위치" if topic else ""),
        "place": c["place"],
        "light": c["light"],
        "seed": seed if seed is not None else zlib.crc32(f"{c['no']}:{topic}".encode()) % 2 ** 31,
        "people": engine["people"],
    }


def plan(number, topic="", shots=4, seconds=5, motion_id=None, seed=None, character="", wardrobe="", product=""):
    engine, c = category(number)
    n = max(1, min(8, int(shots)))
    size_list = sizes(n)
    cams = cameras(c, size_list, motion_id)
    trans = transitions(size_list, cams)
    anc = anchors(c, engine, topic, seed, character, wardrobe, product)
    out = []
    for i, (action, size, cam, tr) in enumerate(zip(beats(c, n), size_list, cams, trans), 1):
        shot = {"no": i, "seconds": seconds, "start": (i - 1) * seconds, "size": size, "camera": cam,
                "transition": tr, "action": action}
        shot["prompt"] = shot_prompt(shot, c, engine, anc, topic)
        out.append(shot)
    return {"category": c["no"], "name": c["name"], "topic": topic, "anchors": anc, "shots": out,
            "multishot": multishot(out, c, engine, anc, topic)}


def fixed(anc):
    parts = [f"인물 {anc['character']}", f"옷 {anc['wardrobe']}"]
    if anc["product"]:
        parts.append(f"제품 {anc['product']}")
    return "고정: " + "; ".join(parts) + f"; 시드 {anc['seed']}."


def shot_prompt(shot, c, engine, anc, topic):
    if shot["no"] == 1:
        start = "첨부 사진을 첫 장면으로 써."
    elif shot["transition"] in ("continuous", "whip"):
        start = "앞 컷의 마지막 장면을 첫 장면으로 써."
    else:
        start = "앞 컷과 같은 인물·옷·장소에서 새 각도로 시작해."
    p = motion.get(shot["camera"])
    head = f"주제: {topic}. " if topic else ""
    return (f"{head}{start} {shot['seconds']}초, 한 컷, {SIZES[shot['size']][0]}. {c['place']}, {c['who']}. "
            f"{shot['action']}. 카메라: {p['ko']} ({p['prompt']}). {c['light']}, 얕은 심도. {fixed(anc)} "
            f"{engine['layout']} {engine['quality']} {engine['people']}")


def multishot(shots, c, engine, anc, topic):
    """One prompt that describes every shot, for generators with native multi-shot."""
    total = sum(s["seconds"] for s in shots)
    lines = [f"Multi-shot video, {len(shots)} shots, {total} seconds total, vertical 9:16, one continuous story.",
             f"주제: {topic or '(여기에 입력)'}. 장소: {c['place']}. 조명: {c['light']}.",
             "Keep identical in every shot / 모든 컷에서 유지: " + fixed(anc)]
    for s in shots:
        p = motion.get(s["camera"])
        lines.append(f"[{TRANSITIONS[s['transition']][1]} Shot {s['no']} | {s['start']}-{s['start'] + s['seconds']}s | "
                     f"{SIZES[s['size']][1]} | {p['prompt']}] {s['action']}")
    lines += [engine["layout"], engine["quality"], engine["people"], "확인하지 않은 가격·효과·수익·후기는 넣지 마."]
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("category", type=int)
    p.add_argument("--topic", default="")
    p.add_argument("--shots", type=int, default=4)
    p.add_argument("--seconds", type=int, default=5)
    p.add_argument("--motion", help="모든 컷에 같은 카메라 움직임")
    p.add_argument("--seed", type=int)
    p.add_argument("--json", action="store_true")
    a = p.parse_args()
    result = plan(a.category, a.topic, a.shots, a.seconds, a.motion, a.seed)
    if a.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
        return
    print(result["multishot"])
    for s in result["shots"]:
        print(f"\n[컷 {s['no']}]\n{s['prompt']}")


if __name__ == "__main__":
    main()
