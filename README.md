# Script Reader

화면의 선택 영역을 주기적으로 캡처 → 일본어 OCR → 한자 위에 히라가나 읽기(후리가나)를 표시하고, 단어를 누르면 사전 링크(네이버 일본어사전, Jisho, Weblio)를 보여줍니다.

화면(UI)은 브라우저에서 열립니다. 파이썬은 OCR과 읽기 분석만 담당하고, 화면 캡처는 브라우저의 화면 공유 기능을 씁니다.

## 설치 (Linux, 가상환경 권장)
```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```
- PyCharm에서는 Settings → Python Interpreter에서 위 `.venv`를 프로젝트 인터프리터로 지정하면 됩니다.
- RapidOCR은 첫 실행 때 일본어 인식 모델을 자동으로 내려받습니다 (인터넷 필요, 한 번만).
- manga-ocr 엔진은 선택 사항입니다. 아래 'manga-ocr 설치'를 참고하세요.
- Tesseract 엔진은 선택 사항입니다. 쓰려면 `sudo apt install tesseract-ocr tesseract-ocr-jpn tesseract-ocr-jpn-vert`. Tesseract는 오른쪽 **이미지 전처리**를 켜야 잘 읽습니다.
- PyQt 같은 GUI 라이브러리가 필요 없어서 시스템 패키지 없이 pip만으로 설치됩니다.

## 실행
- `python main.py` → 기본 브라우저에 `http://localhost:8765/`가 열립니다. (Chrome / Firefox 권장)
  - 옵션: `--port 9000` (다른 포트), `--no-browser` (브라우저 자동 실행 안 함)
- 이미지 한 장 테스트 (UI 없이): `python read_image.py samples/hard_game.png`

## manga-ocr 설치 (선택)
```
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install manga-ocr
```
- PyTorch CPU 버전(약 200MB)을 설치합니다. 첫 사용 때 manga-ocr 모델(약 400MB)을 Hugging Face에서 자동으로 내려받습니다.
- NVIDIA GPU를 쓰려면 첫 줄 대신 `pip install torch`로 CUDA 버전을 설치하세요 (용량이 수 GB).
- 설치 후 앱을 다시 실행하면 설정의 OCR 엔진에서 `manga-ocr`를 고를 수 있습니다. 설치하지 않으면 `(미설치)`로 표시됩니다.
- 내 화면에서 어느 엔진이 나은지 비교: `python compare_ocr.py` (samples 이미지) 또는 `python compare_ocr.py 캡처1.png 캡처2.png`. `--pre`를 붙이면 전처리 전/후도 함께 비교합니다.

## 사용법
1. **화면 공유 시작** → 게임 창(또는 전체 화면)을 고릅니다. 창 하나만 공유하면 창을 옮겨도 영역이 유지됩니다.
2. 대사가 나오는 부분을 드래그해서 영역을 정합니다. (나중에 **영역 선택**으로 다시 지정 가능)
3. 화면이 바뀔 때마다 자동으로 읽고, 같은 화면이면 다시 인식하지 않습니다. 이전 문장은 아래 **이전 문장**에 쌓입니다.
4. 오른쪽 **이미지 전처리**에서 OCR 전에 이미지를 다듬을지 고릅니다 (아래 '처리 순서' 참고).
5. 파란 한자 단어를 누르면 읽기·사전형·사전 링크 카드가 뜹니다. 오른쪽 **설정**에서 후리가나/단어 목록 표시, 글자 크기, 인식 주기, OCR 엔진을 바꿀 수 있습니다.
- 스크린샷을 `Ctrl+V`로 붙여넣거나, 이미지 파일을 끌어다 놓거나, **이미지 열기**로도 읽을 수 있습니다.

## 처리 순서
```
화면 공유 캡처 → 이미지 전처리 (선택) → OCR (RapidOCR / manga-ocr / Tesseract) → 한자 읽기 분석 → 화면 표시
```
- 전처리는 OCR 엔진과 상관없이 켜고 끌 수 있습니다. 끄면 캡처한 이미지를 그대로 OCR에 넘깁니다.
- 전처리는 단계마다 따로 켜고 끕니다. 켠 단계만 아래 순서대로 적용됩니다.

  | 순서 | 단계 | 세부 값 | 언제 쓰나 |
  |---|---|---|---|
  | 1 | 확대 | 배율 1~4 (1이면 안 함) | 글씨가 작을 때 |
  | 2 | 흑백(회색조) 변환 | | 색이 있는 배경·글자 |
  | 3 | 색 반전 | | 어두운 배경에 밝은 글자 (Tesseract는 밝은 배경의 어두운 글자를 잘 읽음) |
  | 4 | 노이즈 제거 (가우시안 블러) | 블러 크기 | 배경에 자글자글한 무늬가 있을 때 |
  | 5 | 이진화 | 고정 임계값 / 자동(Otsu) / 적응형(Block Size, C) | 글자와 배경을 흑백으로 확실히 나눌 때. 배경 밝기가 고르지 않으면 적응형 |
  | 6 | 글자 영역만 잘라내기 | | 캡처 영역에 빈 공간이 많을 때 |
- 글자 영역 자르기는 글자가 밝든 어둡든 동작합니다. 이진화를 안 켰으면 자동 임계값으로 글자 위치만 찾고, 지금 단계까지 처리된 이미지를 잘라서 넘깁니다.
- 예전 앱의 전처리(확대 → 색 반전 → 블러 → 적응형 이진화)는 1, 3, 4, 5(적응형)를 켜면 같습니다.
- 전처리를 켜면 오른쪽 **캡처 영역** 칸에 OCR에 실제로 들어간 이미지(전처리 결과)가 보여서 값을 조절하며 확인할 수 있습니다. 칸 위의 `전처리 결과 / 원본` 버튼으로 원본과 번갈아 볼 수 있습니다. 값을 바꾸면 마지막 이미지를 바로 다시 인식합니다.
- RapidOCR은 대부분 전처리 없이도 잘 읽습니다. 샘플 4장에서 확대+자르기를 했을 때 1장은 오히려 글자가 중복 인식됐으니, 필요할 때만 켜는 것을 권합니다.

## 구성
| 역할 | 사용 기술 | 이유 |
|---|---|---|
| 화면 | 브라우저 (HTML/CSS/JS, `web/`) | 일본어 글꼴과 후리가나(`<ruby>`) 표시가 가장 깔끔하고, 링크는 브라우저 새 탭으로 바로 열림 |
| 화면 캡처 | 브라우저 화면 공유 (`getDisplayMedia`) | X11/Wayland 모두 동작. mss는 Wayland에서 검은 화면만 찍힘 |
| 서버 | 파이썬 표준 라이브러리 `http.server` (`web_server.py`) | 추가 설치 없음. `127.0.0.1`에서만 열려서 다른 컴퓨터에서는 접속 불가 |
| OCR (기본) | RapidOCR (PaddleOCR 일본어 모델, onnxruntime) | pip만으로 설치되고, 게임 화면처럼 배경이 복잡하거나 테두리 글자도 잘 읽음 |
| OCR (선택) | manga-ocr (+ RapidOCR 글자 위치 검출) | 만화·게임 글꼴, 세로쓰기에 강함. 글자 위치를 찾는 기능이 없어서 RapidOCR로 줄 위치를 찾고 줄마다 잘라 읽음. 글자 없는 화면에서 문장을 지어내는 문제도 이렇게 막음. PyTorch가 필요해서 기본값은 아님 |
| OCR (선택) | Tesseract | 단색 배경 문서에서는 빠름. 복잡한 배경에서는 글자가 깨짐 |
| 읽기 | SudachiPy + sudachidict_core | 문맥 기반 형태소 분석. pykakasi는 `今日は`를 `こんにちは`로 읽는 등 오류가 있음. fugashi + UniDic과 예문 9개로 비교했을 때 8개는 같았고, `日本語`는 Sudachi가 한 단어(にほんご)로, fugashi는 `日本[にっぽん]`+`語`로 나눠서 Sudachi를 유지 |
| 사전 | 네이버 일본어사전 / Jisho / Weblio 링크 | 활용형(行き) 대신 사전형(行く)으로 검색 |

## 파일
- `compare_ocr.py` 설치된 OCR 엔진 결과·속도 비교
- `main.py` 실행 진입점 / `web_server.py` 로컬 서버 / `web/` 화면(index.html, style.css, app.js)
- `module/pipeline.py` 이미지 → (전처리) → OCR → 읽기 분석을 한 번에 처리
- `module/ocr_module.py`, `module/yomikata_module.py`, `module/dictionary_links.py`, `module/image_preprocesser.py` 기존 백엔드 (`image_preprocesser.py`는 전처리 단계별 함수)
