# 중립형 영상 제작 워크플로

**롱폼 강의용:** [롱폼 기술 세트](../lecture-kit/SKILL.md). 중앙 미러링·오른쪽 강사 사진·챕터·자막을 실제 파일로 조립합니다. `lecture-init`, `lecture-prepare`, `lecture-render` 명령을 사용하며 기존 숏폼 모드와 독립입니다.

실제 촬영본에서 **인물·장소·앵글을 유지하고 동작만 편집**한 제작 과정을 재사용할 수 있게 분리했습니다. 인물명, 브랜드, 계정, API 키, 개인 컴퓨터 경로를 기본값에 넣지 않습니다. 골프뿐 아니라 요리 동작, 제품 사용, 일상 짧은 장면에도 같은 계약을 쓸 수 있습니다.

이것은 생성 모델의 내부 코드·가중치를 복원한 것이 아닙니다. 사용자가 수행하던 제작 절차의 독립 구현입니다. 모델 호출을 가장하지 않으며, **외부 앱에서 생성 → 완료 파일 등록 → 로컬 후처리**를 실제 지원합니다. 원본만 자르는 `source_clip` 모드도 있습니다.

## 실행 환경

Python 3.10+, `ffmpeg`, `ffprobe`가 PATH에 필요합니다. 추가 Python 패키지, GPU, 특정 브라우저가 필요하지 않습니다. 저장소 루트에서 실행합니다.

```sh
python -m video.workflow init output/my-shot/job.json --category 11
```

`job.json`의 `assets.source`를 본인이 제공한 실제 영상으로 바꿉니다. 상대 경로는 **JSON 파일이 있는 폴더 기준**입니다. `identity`는 본인·동의받은 인물의 기준 사진, `motion`은 사용할 수 있는 동작 참고 영상의 로컬 경로입니다. 두 선택 자산은 `null`로 둘 수 있습니다. URL을 몰래 다운로드하지 않습니다.

```sh
# 첫 프레임, 선택 원본 구간, 요청문, 입력 해시를 준비합니다. 생성/과금 없음.
python -m video.workflow prepare output/my-shot/job.json --out output/my-shot/prepared
```

생성 앱에 `prepared/prompt.txt`, 기준 사진과 동작 참고 파일을 넣습니다. `request.json`에서 기준 사진과 원본 클립의 실제 경로를 확인합니다. 얼굴·배경은 기준 사진에서, **움직임만** 동작 참고에서 가져오도록 분리했습니다. 앱에서 계정·모델·가격을 확인하고 한 번 제출한 작업 ID를 기록하세요. 응답이 늦으면 기존 이력을 먼저 확인합니다.

완료 MP4를 직접 저장한 뒤 등록합니다. 예시의 모델과 작업 ID는 실제 값으로 교체해야 합니다.

```sh
python -m video.workflow register output/my-shot/job.json output/my-shot/generated.mp4 --provider chosen-app --model chosen-model --job-id actual-job-id --credits 0 --out output/my-shot/result.json
python -m video.workflow finish output/my-shot/job.json --result output/my-shot/result.json --out output/my-shot/final-v1
```

`--credits`는 실제 확인한 사용량입니다. 모르면 생략하면 `null`이며 0으로 꾸미지 않습니다. 등록 영수증은 운영자가 입력한 기록이고 서비스 API에서 독립 검증한 청구서는 아닙니다. 설정의 `credit_budget` 초과 여부는 납품 manifest에 남기며 이 프로그램 자체는 생성 비용을 쓰지 않습니다.

## 원본 하이라이트만 쓰기

```sh
python -m video.workflow init output/source-shot/job.json --mode source_clip --category 18
# assets.source, range.start/end를 편집합니다.
python -m video.workflow finish output/source-shot/job.json --out output/source-shot/final-v1
```

여러 컷 콘티·후보 선택·연결은 기존 [`generate.py`](../generate.py), 컷 분석은 [`reverse.py`](../reverse.py), 긴 영상은 [`longform.py`](../longform.py)를 그대로 사용합니다. 이 모듈은 단일 클립 마무리와 검수의 경계입니다. `generate.py` 결과를 새 생성 완료 파일로 등록해 마무리할 수도 있습니다.

## 설정 계약

|항목|의미|
|---|---|
|`category`|기존 32개 카테고리 번호. 특정 계정의 게시 분류를 바꾸지 않음|
|`intent`|실제로 보여줄 동작 한 가지. 모델에 전달하는 요청|
|`range.start/end`|원본의 초 단위 구간. `end: null`은 원본 끝|
|`preserve`|identity/background/wardrobe/camera 유지 요청. 검수 통과를 보장하는 플래그가 아님|
|`output.speed`|0.5~2.0. 생성은 정상 속도로 요청하고 후처리에서 한 번만 적용|
|`output.fit`|`strict`: 비율이 다르면 중단. `contain`: 명시적으로 여백 허용. 임의 크롭 없음|
|`audio.mode`|`source`: 원본 소리 / `generated`: 제공된 결과물 소리 / `none`: 무음|
|`audio.offset_seconds`|원본 구간의 오디오를 영상보다 늦추면 양수, 당기면 음수. **배속 적용 전** 초 단위|
|`audio.gain`|선형 음량 배수. 기술 검수에서 clipping이 발견되면 실패|
|`audio.fade_in/out`|**최종 출력 기준** 초 단위. 짧은 영상에서는 각 길이를 절반 이내로 제한|
|`metadata`|제목·설명·태그·주제·선택 링크. 링크 기본값 null, 홍보 엔딩·음악 자동 추가 없음|
|`benchmarks`|실제 원문 URL·지표 이름·값·관찰 시각·관찰 범위·배운 점. API 키나 타인 미디어는 넣지 않음|

원본보다 긴 생성 영상에는 부족한 오디오 길이만 무음을 채우고, 최종 영상보다 긴 오디오는 잘립니다. `manifest.json`의 시간표와 실제 말끝을 확인하세요. 음성을 새로 생성하거나 입 모양을 맞추는 기능은 없습니다. 배경·얼굴의 동일성과 동작의 자연스러움은 실제 영상을 비교해야 합니다.

## 검수와 납품

`final-v1/`에 `final.mp4`, `cover.png`, 5개 표본 JPG, `caption.txt`, `ffmpeg-command.json`, `manifest.json`이 생성됩니다. 원본과 이전 출력 폴더를 덮어쓰지 않습니다.

자동 검수: 전체 디코딩, 해상도, FPS, 길이, 오디오 존재, 원래 채널 수를 유지한 PCM 샘플 피크. 샘플 피크 검사는 true-peak 측정이나 이미 녹음된 왜곡의 판별을 대신하지 않습니다. **자동 통과는 자연스러운 얼굴·손·클럽이나 청취 완료를 뜻하지 않습니다.** 표본과 전체 영상을 재생해 배경·인물·관절·도구 변형, 임팩트 타이밍, 원음·말끝, 모바일 크롭을 확인합니다. 급격한 동작은 추가 고밀도 프레임으로 확인하세요.

실제 검수한 뒤에만 다음 기록을 남깁니다.

```sh
python -m video.workflow review output/my-shot/final-v1 --reviewer editor --visual pass --audio pass --notes "전체 재생, 동작 순간 확대, 타구음 정렬 확인"
# 무음 출력만 --audio not_applicable. 결함이 있으면 pass 대신 fail.
```

`awaiting_review → ready/review_rejected`로 바뀌며 정확한 최종 SHA-256에 묶입니다. 검수 후 파일이 바뀌면 재검수 전 통과 기록을 사용할 수 없습니다. `ready`는 공개 게시가 아닙니다. 채널별 로그인·중복·AI 표시·공개 URL·재생 검증은 승인된 별도 게시 단계입니다.

## 테스트

```sh
python -m unittest discover -s tests -p test_workflow.py -v
```

합성 테스트 패턴과 짧은 오디오 펄스로 배속 후 소리 위치, 가로 결과 거부, 원본 구간, 파일 변경 감지, 무음 처리, 전체 렌더를 검사합니다. 실제 인물 자산·서비스 로그인·유료 생성·SNS 게시를 테스트에서 실행하지 않습니다.

[아키텍처와 확장 계약](ARCHITECTURE.md)
