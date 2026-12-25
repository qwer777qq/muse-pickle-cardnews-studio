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
|`motion_presets.json`, `motion.py`|카메라 움직임 21개. 앱에 넣는 영어 문장과 내 컴퓨터에서 사진·영상을 움직이는 값|
|`shotplan.py`|분야 번호와 주제로 여러 컷 계획(컷 크기·카메라·길이·전환·고정 요소)|
|`keyframes.py`|영상의 첫·마지막 장면 추출, 시작·끝 사진 요청서, 시작→끝 사진 로컬 대체본|
|`generate.py`|컷 만들기 → 후보 고르기 → 이어 붙이기 → 음성 합치기|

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

## 카메라 움직임·여러 컷 계획·시작/끝 사진 (`motion.py`, `shotplan.py`, `keyframes.py`)

Higgsfield와 Seedance에서 공개적으로 보이는 기능을 보고 따로 만들었습니다. 두 회사의 코드, 모델, 비공개 API는 쓰지 않고 호출하지도 않습니다. **로컬에서 만드는 영상은 사진을 확대·이동·회전하는 흉내이며 AI 생성 영상이 아닙니다.** 새 각도, 가려진 옆모습, 앞뒤 물체의 원근 차이는 만들지 못합니다.

| 공개된 기능 | 이 저장소의 구현 | 차이·한계 |
|---|---|---|
| 카메라 움직임을 이름으로 고르기 ([Higgsfield 공식 사이트](https://higgsfield.ai)) | `motion_presets.json` 21개: 고정, 달리 인·아웃, 크래시 줌 인·아웃, 얼굴로 밀고 들어가기, 패닝·틸트, 크레인 업·다운, 좌우로 돌기, 불릿 타임, 옆으로 따라가기, 핸드헬드, 휩 팬, FPV 드론, 스노리캠, 더치 앵글. 각각 영어 문장(`prompt`)과 한글 이름 | 영어 문장은 일반 촬영 용어입니다. 앱마다 알아듣는 정도가 다릅니다 |
| 사진 한 장으로 영상 만들기 (Seedance 논문의 이미지→영상) | `motion.py`, `generate.py --backend still`: 사진을 프리셋대로 움직여 1080x1920, 30fps MP4 출력. 모델·GPU 없음 | 사람·물체는 움직이지 않습니다. 돌기·크레인·드론·스노리캠은 기울기와 이동으로 비슷하게만 보입니다 (`limit` 항목) |
| 반복 영상·입체감 | `--loop`: 끝 장면이 첫 장면으로 돌아옴. `--parallax`: 흐린 배경과 선명한 사진 두 겹이 반대로 흐름 | 깊이를 계산하지 않습니다. 두 겹은 같은 사진입니다 |
| 한 번에 여러 컷 ([Seedance 1.0](https://arxiv.org/abs/2506.09113)) | `shotplan.py`: 컷마다 크기(와이드·미디엄·클로즈업), 카메라, 길이, 전환(이어서·컷·휩), 고정 요소(인물 설명·옷·제품·시드). 한 덩어리 프롬프트(`multishot.txt`)와 컷별 프롬프트 | 글로 된 계획입니다. 실제로 여러 컷을 한 번에 만드는 것은 앱의 모델입니다. 시드는 앱이 받을 때만 의미가 있습니다 |
| 시작·끝 사진으로 한 컷 만들기 (여러 생성 앱의 이미지 입력) | `keyframes.py`: 첫·마지막 장면 추출, 컷별 요청서 `requests.json`(앱에 손으로 넣을 문장·사진·시드). `--keyframes 폴더`의 `K.jpg`가 컷 K의 시작, `K+1.jpg`가 끝 | 로컬 대체본은 시작 사진을 움직이다 끝 사진으로 겹쳐 바뀌는 디졸브입니다. 중간 동작을 새로 만들지 않습니다 |
| 컷 이어 붙이기 | 앞 컷 마지막 장면에서 시작한 컷은 첫 장면이 같은 그림(SSIM 0.95 이상)이면 그 1프레임을 빼고 붙임. 1080x1920, 30fps, BT.709, H.264(CRF 16), 음성은 그림 길이에 맞춤 | 색 보정은 하지 않습니다. 앱마다 색이 다르면 편집에서 맞춰야 합니다 |

### 움직임 품질

- 확대·이동·회전을 프레임마다 소수점 단위로 계산합니다(ffmpeg `perspective`, cubic). 2배 크게 계산한 뒤 줄여서 느린 움직임에 계단 현상이 없습니다. `--supersample 1`이면 빠르지만 덜 매끄럽습니다.
- 시작과 끝은 천천히 가속·감속합니다. 크래시 줌과 휩 팬만 빠르게 움직이고 잔상(`tmix`)을 넣습니다.
- 회전과 흔들림이 있어도 사진 밖이 보이지 않게 확대 배율과 위치를 제한합니다. 21개 프리셋은 이 제한 없이도 모든 프레임이 사진 안에 있는지 테스트합니다(세로·가로·정사각형).
- 프리셋 21개를 실제 풍경 사진으로 만들어 프레임 5장씩 눈으로 확인했습니다. 검은 테두리, 튀는 프레임, 컷 연결 멈춤은 보이지 않았습니다.

```bash
python video/motion.py --list
python video/motion.py 사진.jpg dolly_in out.mp4 --seconds 5
python video/motion.py 사진.jpg push_in_face out.mp4 --focus 0.5,0.3   # 얼굴 위치로 들어가기
python video/motion.py 영상.mp4 handheld out.mp4                      # 영상에 흔들림 추가
python video/motion.py 사진.jpg - out.mp4 --parallax
python video/shotplan.py 5 --topic "무선 청소기" --shots 4
python video/keyframes.py between 시작.jpg 끝.jpg out.mp4 --motion dolly_in
# 사진 한 장으로 4컷 계획대로 만들기 (모델 없음)
python video/generate.py 5 out --backend still --reference 제품.jpg --plan 4 --topic "무선 청소기"
# 앱에서 만든 컷을 계획에 맞춰 연결, 컷 3은 keys/3.jpg에서 시작
python video/generate.py 5 out --clips clips --plan 4 --keyframes keys
```

- `--backend still`에서 `--takes`를 2 이상으로 하면 다른 카메라 움직임으로 후보를 만들고 점수로 고릅니다. 계획한 카메라를 그대로 쓰려면 `--takes 1`(기본값)로 두세요. 고른 움직임은 파일 이름(`take-1-2-dolly_in.mp4`)에 남습니다.
- 사진에는 본인, 동의받은 사람, 제품만 쓰세요. 유명인 얼굴을 움직이는 데 쓰지 않습니다(위 인물 규칙).
- 만들지 못한 것: 돌리 줌(배경만 늘어나는 효과)은 깊이 정보가 있어야 해서 넣지 않았습니다. 360도 회전, 인물만 고정한 스노리캠도 사진 한 장으로는 만들 수 없습니다.
