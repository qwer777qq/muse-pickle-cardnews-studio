# 영상 프롬프트 구조

저장소 하나에서 카드뉴스와 영상을 함께 관리합니다. 카테고리 번호 32개도 같습니다.

```mermaid
flowchart LR
    C[categories.json<br>분야별 장면·카메라·조명] --> B[build.py]
    E[engine.json<br>공통 품질·인물 규칙] --> B
    B --> P[prompts/01~32.md]
    P --> M[메타 뮤즈·피클·힉스필드]
    R[사용 가능한 참고 영상] --> V[reverse.py<br>컷 길이와 대표 장면]
    V --> D[수정할 프롬프트 초안]
    D --> M
```

|파일|역할|
|---|---|
|`engine.json`|모든 분야에 들어가는 문장. 여기만 고치면 32개가 함께 바뀝니다.|
|`categories.json`|분야별 장면, 4컷 흐름, 조회수 10만 이상 참고 링크|
|`build.py`|문서 생성. `python video/build.py`|
|`reverse.py`|참고 영상의 컷을 재서 초안 작성. `python video/reverse.py 영상.mp4 결과폴더`|

## 품질 기준

- 40초를 10초짜리 4컷으로 나눕니다. 한 컷에는 동작 하나와 카메라 움직임 하나만 넣습니다.
- 참고 사진과 앞 컷의 마지막 장면으로 인물을 유지합니다.
- 글자와 로고는 생성하지 않고 편집에서 넣습니다.

## 인물 규칙

- 말하고 움직이는 인물은 가상 인물, 본인, 동의받은 사람만 씁니다.
- 유명인 소식은 사용 허락을 받은 실제 사진을 정지 화면으로 넣습니다. 얼굴을 합성하거나 입을 움직이지 않습니다.

## 한계

- 프롬프트에 있는 GitHub 주소를 앱이 자동으로 읽는다고 보장할 수 없어서, 각 프롬프트만 복사해도 작동하게 만들었습니다.
- `reverse.py`는 컷 길이를 잽니다. 원본 프롬프트나 Higgsfield·Seedance 모델을 복원하지 않습니다.
- 32개 프롬프트로 실제 영상을 만들어 비교한 결과는 아직 없습니다.

## 영상 생성 파이프라인 (`video/generate.py`)

공개 논문 초록([Seedance 1.0](https://arxiv.org/abs/2506.09113), [Seedance 1.5 pro](https://arxiv.org/abs/2512.13507))에 나온 단계를 참고해 독립적으로 구현했습니다. Seedance의 모델 파일이나 코드는 들어 있지 않으며, 같은 화질을 보장하지 않습니다.

| 논문에 공개된 기능 | 이 저장소의 구현 | 차이 |
|---|---|---|
| 여러 컷을 한 번에 생성 | 카테고리 → 4컷 콘티 → 앞 컷의 마지막 장면을 다음 컷에 전달 | 컷을 하나씩 만들어 연결 |
| 글·이미지로 영상 생성을 한 모델에서 처리 | `wan`: 첫 컷은 글, 다음 컷은 이미지로 시작 | 공개 모델 Wan2.2 TI2V-5B 사용 |
| 상세한 장면 설명 | `categories.json` + `engine.json` | 규칙으로 작성 |
| 보상 모델로 품질 학습 | 후보를 여러 개 만들어 선명도와 앞 컷 연결 점수로 선택 | 학습 없음. 손·얼굴 오류는 사람이 확인 |
| 영상·음성 동시 생성, 입 모양 맞춤 | 음성 파일을 마지막에 합침 | 입 모양은 맞추지 않음 |
| 증류로 속도 향상 | 없음 | 미구현 |

```bash
# 뮤즈·피클·힉스필드에서 받은 1.mp4~4.mp4를 연결 (2b.mp4처럼 후보 추가 가능)
python video/generate.py 5 out --clips clips --voice voice.mp3
# NVIDIA GPU에서 직접 생성 (모델 약 34GB 다운로드, 실제 생성은 아직 미검증)
pip install -r video/requirements-gpu.txt
python video/generate.py 5 out --backend wan --topic "무선 청소기" --takes 2
# 모델 없이 연결 과정만 점검
python video/generate.py 5 out --backend test --seconds 1
```

결과는 `out/final.mp4`, 컷별 점수와 프롬프트는 `out/report.json`에 저장됩니다. `--reference`에는 본인, 동의받은 사람, 제품 사진만 사용하세요.
