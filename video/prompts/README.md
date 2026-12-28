# 영상 프롬프트와 실제 제작

롱폼 강의는 [중앙 미러링 강의 기술 세트](../lecture-kit/SKILL.md)에서 시작합니다. 실제 자료·강사 사진·음성·챕터·자막을 설정하고 16:9로 조립할 수 있습니다.

[01~32 분야별 프롬프트](../../VIDEO_PROMPTS.md)는 기존처럼 복사해 사용할 수 있습니다.

원본 인물·배경을 유지하는 동작 편집, 조금 빠른 속도, 원음 동기화, 실제 MP4 검수까지 이어가려면 **[중립형 제작 워크플로](../workflow/README.md)**를 사용하세요.

```sh
python -m video.workflow init output/my-shot/job.json --category 11
```

계정·브랜드·인물명 없이 설정 JSON으로 동작합니다. 외부 앱의 생성 완료 파일을 등록하고 로컬에서 마무리하며, 생성이나 게시를 실행했다고 가장하지 않습니다.

[설계도](../workflow/ARCHITECTURE.md) · [기존 다중 컷 생성·연결](../ARCHITECTURE.md)
