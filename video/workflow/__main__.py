"""python -m video.workflow --help"""
import argparse
import json
import subprocess
from pathlib import Path

from . import pipeline, spec


# @effect
def main(argv=None):
    p = argparse.ArgumentParser(description="중립형 숏폼·롱폼 제작: 준비 → 실제 자산 연결 → 편집 → 검수. 자동 생성·게시 없음.")
    sub = p.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init", help="중립형 작업 JSON 생성")
    init.add_argument("job", type=Path)
    init.add_argument("--mode", choices=["motion_edit", "source_clip"], default="motion_edit")
    init.add_argument("--category", type=int, default=11)
    prepare = sub.add_parser("prepare", help="원본 클립·첫 프레임·생성 요청문 준비; 생성 제출 없음")
    prepare.add_argument("job", type=Path)
    prepare.add_argument("--out", type=Path, required=True)
    register = sub.add_parser("register", help="실제 생성 완료 파일과 작업 ID·비용을 등록")
    register.add_argument("job", type=Path)
    register.add_argument("clip", type=Path)
    register.add_argument("--out", type=Path, required=True)
    for key in ("provider", "model", "job-id"):
        register.add_argument("--" + key, required=True)
    register.add_argument("--credits", type=float, help="확인한 실제 사용량, 모르면 생략(null)")
    finish = sub.add_parser("finish", help="배속·원음 정렬·MP4·표지·기술 검수")
    finish.add_argument("job", type=Path)
    finish.add_argument("--result", type=Path)
    finish.add_argument("--out", type=Path, required=True)
    review = sub.add_parser("review", help="실제 시청·청취 결과를 최종 파일 해시에 연결")
    review.add_argument("folder", type=Path)
    review.add_argument("--reviewer", required=True)
    review.add_argument("--visual", choices=["pass", "fail"], required=True)
    review.add_argument("--audio", choices=["pass", "fail", "not_applicable"], required=True)
    review.add_argument("--notes", required=True)
    lecture_init = sub.add_parser("lecture-init", help="16:9 롱폼 강의·중앙 미러링 설정 생성")
    lecture_init.add_argument("job", type=Path)
    for command in ("lecture-prepare", "lecture-render"):
        lp = sub.add_parser(command, help="롱폼 요청서 준비" if command.endswith("prepare") else "실제 강의 자산으로 조립·검수")
        lp.add_argument("job", type=Path)
        lp.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    try:
        if a.command in ("init", "lecture-init"):
            if a.command == "lecture-init":
                from . import lecture
                job = lecture.validate(lecture.template())
            else:
                job = spec.validate(spec.template(a.mode, a.category))
            a.job.parent.mkdir(parents=True, exist_ok=True)
            with a.job.open("x", encoding="utf-8") as f:
                json.dump(job, f, ensure_ascii=False, indent=2)
            result = a.job
        elif a.command in ("lecture-prepare", "lecture-render"):
            from . import lecture
            result = lecture.prepare(a.job, a.out) if a.command == "lecture-prepare" else lecture.render(a.job, a.out)
        elif a.command == "prepare":
            result = pipeline.prepare(a.job, a.out)
        elif a.command == "register":
            result = pipeline.register_result(a.job, a.clip, a.out, a.provider, a.model, a.job_id, a.credits)
        elif a.command == "finish":
            result = pipeline.finish(a.job, a.out, a.result)
        else:
            result = pipeline.review(a.folder, a.reviewer, a.visual, a.audio, a.notes)
    except (ValueError, KeyError, OSError, RuntimeError, subprocess.TimeoutExpired) as error:
        p.exit(2, f"오류: {error}\n")
    print(result)


if __name__ == "__main__":
    main()
