"""categories.json + engine.json -> prompts/NN.md and VIDEO_PROMPTS.md. Standard library only."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load():
    read = lambda name: json.loads((HERE / name).read_text(encoding="utf-8"))
    return read("engine.json"), read("categories.json")


def shots(c):
    """Four shots of ten seconds: the hook, then the category's three story beats."""
    return [f"0-10초 {c['scene']}. 제목 자리: '{c['hook']}'"] + [
        f"{i * 10}-{i * 10 + 10}초 {beat}" for i, beat in enumerate(c["flow"], 1)]


def prompt(c, e):
    lines = [
        f"{c['name']} 숏폼 영상을 만들어 줘. {c['format']}, 40초, 4컷.",
        "내 주제: (여기에 입력)",
        "첨부 사진이 있으면 인물·제품·장소의 기준으로 써.",
        f"장소: {c['place']}", f"인물: {c['who']}", f"행동: {c['act']}",
        *shots(c),
        f"카메라: {c['camera']}", f"조명: {c['light']}, 얕은 심도, 영화 같은 색감",
        f"디테일: {c['detail']}", e["layout"], e["quality"], e["people"]]
    if c["photo_news"]:
        lines.append(e["photo_news"])
    if c["caution"]:
        lines.append(f"주의: {c['caution']}")
    lines += ["확인하지 않은 가격·효과·수익·후기는 넣지 마.", e["fallback"]]
    return "\n".join(lines)


def clips(c, e):
    """One self-contained prompt per shot, for generators that make short clips."""
    out = []
    for i, shot in enumerate(shots(c)):
        action = shot.split("초 ", 1)[1].split(". 제목 자리")[0]
        start = "첨부 사진을 첫 장면으로 써." if i == 0 else "앞 컷의 마지막 장면을 첫 장면으로 써."
        out.append(f"{start} 10초, 한 컷. {c['place']}, {c['who']}. {action}. "
                   f"카메라는 천천히 한 방향으로만. {c['light']}, 얕은 심도. {e['layout']} {e['quality']} {e['people']}")
    return out


def page(c, e):
    cut = "\n\n".join(f"**컷 {i}**\n\n```text\n{t}\n```" for i, t in enumerate(clips(c, e), 1))
    refs = "\n".join(f"- {r['platform']} [{r['views']:,}회]({r['url']}) · {r['basis']}" for r in c["refs"])
    return (f"# {c['no']:02d} {c['name']} 영상\n\n`내 주제`만 바꾸고 아래 상자를 복사하세요.\n\n"
            f"```text\n{prompt(c, e)}\n```\n\n## 컷별로 만들기 (힉스필드 Seedance 등)\n\n{cut}\n\n첫 문장 방식: {c['pattern']}\n\n## 조회수 10만 이상 참고\n\n{refs}\n\n"
            "제목과 조회수만 확인했습니다. 영상 장면은 분석하지 않았고, 구성은 직접 만들었습니다.\n\n"
            f"[전체 32개]({e['repo']}/blob/main/VIDEO_PROMPTS.md)\n")


def build():
    e, cats = load()
    files = {HERE / "prompts" / f"{c['no']:02d}.md": page(c, e) for c in cats}
    rows = "\n".join(f"|[{c['no']:02d} {c['name']}](video/prompts/{c['no']:02d}.md)|{c['hook']}|" for c in cats)
    files[HERE.parent / "VIDEO_PROMPTS.md"] = (
        "# 숏폼 영상 프롬프트 32개\n\n1. 내 분야를 눌러 회색 상자를 복사합니다.\n2. 메타 뮤즈나 피클에 참고 사진 1장과 함께 붙여 넣습니다.\n"
        "3. `내 주제`를 바꿉니다. 이상한 컷은 그 컷만 다시 요청합니다.\n\n"
        "앱과 계정에 따라 만들 수 있는 영상 길이가 다릅니다. 40초가 한 번에 안 되면 10초씩 나눠 만드세요.\n\n"
        f"|분야|첫 문장 예시|\n|---|---|\n{rows}\n\n[구조](video/ARCHITECTURE.md) · [카드뉴스 프롬프트](PROMPTS.md)\n")
    return files


if __name__ == "__main__":
    for path, text in build().items():
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    print("built", len(build()))
