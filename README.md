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
- `python main.py` → 기본 브라우저에 `http://localhost:8765/`가 열립니다. (Chrome, Edge 같은 Chromium 계열 브라우저만 지원)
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
6. **번역 오버레이**를 누르면 번역문이 게임 화면 위에 뜹니다 (아래 '번역 오버레이' 참고).
- 스크린샷을 `Ctrl+V`로 붙여넣거나, 이미지 파일을 끌어다 놓거나, **이미지 열기**로도 읽을 수 있습니다.

## 번역 오버레이
번역문을 게임 위에 띄우는 반투명 창입니다. 브라우저가 아니라 파이썬이 띄웁니다. 전체 화면 게임보다 위에 표시되는 layer-shell을 쓰며, KDE Wayland 기준입니다.
- 시스템 패키지가 필요합니다: `sudo pacman -S pyside6 layer-shell-qt`. 이 창만 `.venv`가 아닌 시스템 파이썬(`/usr/bin/python3`)으로 실행됩니다.
- **문장을 AI로 번역**을 켜 두어야 새 문장이 자동으로 나옵니다.
- 오른쪽 **번역 오버레이** 칸에서 배경 불투명도, 글자 크기·색, 최대 너비, 모니터, 원문 표시를 바꾸면 바로 반영됩니다. 설정은 `~/.config/script-reader/overlay.json`에 저장됩니다.
- 평소에는 클릭이 게임으로 통과합니다. **위치 옮기기**를 누르면 드래그할 수 있고, 바깥을 클릭하거나 `Esc`를 누르면 저장됩니다 (60초가 지나도 끝남).
- 화면 전체를 공유하면 오버레이도 함께 캡처될 수 있으니 게임 창만 공유하세요.
- 앱(`main.py`)을 끄면 오버레이도 닫힙니다.

## 처리 순서
```
화면 공유 캡처 → 이미지 전처리 (선택) → OCR (RapidOCR / manga-ocr / Tesseract) → 한자 읽기 분석 → 화면 표시
```
- 전처리는 OCR 엔진과 상관없이 켜고 끌 수 있습니다. 끄면 캡처한 이미지를 그대로 OCR에 넘깁니다.
- 전처리는 단계마다 따로 켜고 끕니다. 켠 단계만 아래 순서대로 적용됩니다.

  | 순서 | 단계 | 세부 값 | 언제 쓰나 |
  |---|---|---|---|
  | 1 | 확대 | 배율 1~4 (1이면 안 함) | 글씨가 작을 때 |
  | 2 | 글자 색 추출 | 글자 색, 허용 오차 | 글자 색이 정해져 있을 때. 그 색만 검정, 나머지는 전부 흰색으로 만듦 (흰 배경에 검정 글자) |
  | 3 | 흑백(회색조) 변환 | | 색이 있는 배경·글자 |
  | 4 | 색 반전 | | 어두운 배경에 밝은 글자 (Tesseract는 밝은 배경의 어두운 글자를 잘 읽음) |
  | 5 | 노이즈 제거 (가우시안 블러) | 블러 크기 | 배경에 자글자글한 무늬가 있을 때 |
  | 6 | 이진화 | 고정 임계값 / 자동(Otsu) / 적응형(Block Size, C) | 글자와 배경을 흑백으로 확실히 나눌 때. 배경 밝기가 고르지 않으면 적응형 |
  | 7 | 글자 영역만 잘라내기 | 가로(x)/세로(y) 여백 (0~100px, 확대 후 이미지 기준) | 캡처 영역에 빈 공간이 많을 때. 글자 끝이 잘리면 여백을 늘림 |
- 글자 색 추출: 색은 색 선택기로 고르거나, **화면에서 고르기**를 누른 뒤 캡처 영역 이미지에서 글자를 클릭해 고릅니다. 미리보기가 작아서 정확히 찍기 어려우므로, 클릭한 곳 주변에서 배경색과 가장 다른 색을 고릅니다. 허용 오차는 R, G, B 각각 이만큼까지 다르면 같은 색으로 봅니다 (0이면 정확히 같은 색만). 글자 가장자리는 배경과 섞여 색이 조금씩 다르므로 20~40 정도를 권합니다. 샘플에서 0으로 하면 마침표(。)가 빠졌습니다.
- 글자 영역 자르기는 글자가 밝든 어둡든 동작합니다. 이진화를 안 켰으면 자동 임계값으로 글자 위치만 찾고, 지금 단계까지 처리된 이미지를 잘라서 넘깁니다.
- 예전 앱의 전처리(확대 → 색 반전 → 블러 → 적응형 이진화)는 1, 4, 5, 6(적응형)을 켜면 같습니다.
- 배경이 움직여 원본이 달라져도 전처리 결과가 이전과 완전히 같으면 OCR을 다시 하지 않습니다. 글자 색 추출이나 이진화로 배경을 지울수록 효과가 큽니다.
- 전처리를 켜면 오른쪽 **캡처 영역** 칸에 OCR에 실제로 들어간 이미지(전처리 결과)가 보여서 값을 조절하며 확인할 수 있습니다. 칸 위의 `전처리 결과 / 원본` 버튼으로 원본과 번갈아 볼 수 있습니다. 값을 바꾸면 마지막 이미지를 바로 다시 인식합니다.
- RapidOCR은 대부분 전처리 없이도 잘 읽습니다. 샘플 4장에서 확대+자르기를 했을 때 1장은 오히려 글자가 중복 인식됐으니, 필요할 때만 켜는 것을 권합니다.

## Claude Code로 이미지 읽기·번역 (선택)
OCR 글자를 고치는 대신, 이 PC에 설치된 Claude Code가 캡처 이미지를 직접 보고 원문을 추출하고 번역합니다. API 키는 필요 없고, Claude Code에 로그인된 계정의 사용 한도를 씁니다.
1. 터미널에서 `claude auth login`으로 로그인합니다 (한 번만).
2. 오른쪽 **AI 문장 복원·번역**에서 서비스를 **Claude Code (이미지 읽기)**로 고릅니다 (AI 설정을 저장한 적이 없으면 기본값).
3. 필요한 기능을 켭니다.

   | 추출 | 번역 | 동작 |
   |---|---|---|
   | 켬 | 켬 | 요청 한 번으로 추출과 번역을 함께 처리 (번역 엔진이 PLaMo면 추출만 요청하고, 그 문장을 PLaMo가 번역) |
   | 켬 | 끔 | 추출만 요청 |
   | 끔 | 켬 | OCR이 읽은 문장을 글자로 보내 번역만 요청 |
- 번역을 꺼 두었을 때는 **이 문장 번역** 버튼으로 지금 보이는 문장만 번역할 수 있습니다.
- OCR 결과가 먼저 뜨고, 다음 인식에서도 같은 문장이면(대사가 다 나오면) AI를 호출합니다. 샘플 이미지 기준으로 2~3초 걸렸습니다.
- 이미지가 마지막으로 보낸 것과 같거나 OCR 문장이 같으면 AI를 다시 호출하지 않습니다. **AI로 다시 읽기**를 누르면 같은 이미지라도 새로 요청합니다.
- **AI로 다시 읽기**와 **이 문장 번역**은 문장마다 한 번만 누를 수 있고, 다음 문장이 나오면 다시 쓸 수 있습니다. 요청이 실패했으면 같은 문장에서도 다시 누를 수 있습니다.
- 화면 공유 중 OCR이 글자를 전혀 못 찾으면 자동으로 호출하지 않으므로 **AI로 다시 읽기**를 누르세요. 추출을 꺼 두고 이 버튼만 써도 됩니다.
- 전처리를 켜도 AI에는 캡처 원본을 보냅니다. 모델은 `haiku`, `sonnet`(기본), `opus` 중에서 고릅니다.
- `ANTHROPIC_API_KEY` 환경 변수가 있어도 쓰지 않습니다 (API 요금이 나가지 않도록).

## AI 문장 복원·번역: API 키 방식 (선택)
OCR이 잘못 읽거나 빠뜨린 글자를 AI로 바로잡고, 문장을 번역합니다. 교정과 번역은 따로 켜고 끌 수 있고 기본은 둘 다 꺼져 있습니다.
1. 오른쪽 **AI 문장 복원·번역**에서 서비스(Claude 또는 ChatGPT)를 고르고 자신의 API 키를 넣고 **저장**합니다.
   - Claude 키: https://console.anthropic.com/ , ChatGPT(OpenAI) 키: https://platform.openai.com/api-keys
   - 키는 이 PC의 `~/.config/script-reader/ai.json`(본인만 읽기 가능)에만 저장되고 프로젝트 폴더나 브라우저에는 저장되지 않습니다. 환경 변수 `ANTHROPIC_API_KEY` / `OPENAI_API_KEY`가 있으면 그것도 씁니다.
2. 모델을 고릅니다. **목록 불러오기**를 누르면 그 키로 쓸 수 있는 모델이 나옵니다. Claude 기본값은 `claude-opus-5-5`이고, 더 싸고 빠르게 쓰려면 `claude-haiku-5-5`를 고르면 됩니다. ChatGPT는 목록을 불러오면 대표 모델을 골라 둡니다.
3. **새 문장을 AI로 교정**을 켭니다. 새 문장이 인식되면 OCR 결과가 먼저 뜨고, AI 교정 결과가 오면 그 문장(후리가나, 사전 링크 포함)으로 바뀝니다. 고친 곳이 있으면 아래에 **OCR 원문**이 함께 보입니다.
- AI에게는 비슷하게 생긴 글자 오인식(ソ/ン, 一/ー 등), 빠지거나 중복된 글자만 고치고 내용을 지어내거나 의역하지 말라고 지시합니다. 확신이 없으면 원문을 그대로 돌려받습니다.
4. **문장을 AI로 번역**을 켜고 **번역할 언어**(한국어 기본, English, 简体中文, 繁體中文)를 고릅니다. 번역은 문장 바로 아래에 보이고, **이전 문장**에도 함께 남습니다.
   - 교정도 켜져 있으면 교정이 끝난 뒤 교정한 문장을 번역합니다. 교정이 실패하면 OCR 문장을 번역합니다.
   - **번역 엔진**은 교정과 같은 AI 서비스(Claude / ChatGPT) 또는 **PLaMo 3 Translate**(아래) 중에서 고릅니다.
- 켠 기능마다 새 문장당 API 요청을 한 번 보내므로 쓴 만큼 요금이 나갑니다(PLaMo는 무료). 같은 문장은 다시 요청하지 않습니다.

### PLaMo 3 Translate로 번역 (선택, 무료·로컬)
[PLaMo 3 Translate](https://huggingface.co/pfnet/plamo-3-translate-2b-GGUF)는 Preferred Networks가 공개한 번역 전용 모델입니다(한국어 포함 53개 언어). PLaMo翻訳 웹 서비스는 API가 없으므로, 공개된 모델을 이 PC에서 [llama.cpp](https://github.com/ggml-org/llama.cpp) 서버로 실행해서 씁니다. API 키와 요금이 없고 문장이 PC 밖으로 나가지 않습니다.
1. llama.cpp를 설치합니다(`llama-server` 명령이 있어야 함). 최신 버전을 쓰세요.
2. 모델을 받고 서버를 켭니다. 2B(약 1.8GB)는 CPU에서도 돌아가고, GPU가 있으면 8B(약 5.3GB)가 더 정확합니다.
   ```bash
   pip install -U huggingface_hub
   hf download pfnet/plamo-3-translate-2b-GGUF plamo-3-translate-2b-Q4_K_M.gguf --local-dir ~/models
   llama-server -m ~/models/plamo-3-translate-2b-Q4_K_M.gguf -c 16384 --port 8000 --alias plamo-3-translate
   ```
3. Script Reader의 **번역 엔진**에서 **PLaMo 3 Translate**를 고릅니다. 서버 주소 기본값은 `http://localhost:8000/v1`입니다. vLLM(`vllm serve … --served-model-name plamo-3-translate`)도 같은 주소 형식으로 쓸 수 있습니다.
- Ollama는 `/v1/completions`에도 채팅 형식을 덧씌워서 지원하지 않습니다. llama-server나 vLLM을 쓰세요.
- 라이선스: PLaMo Community License. 개인·비상업 용도는 신청 없이 무료입니다.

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
- `module/ai_restore.py` AI 문장 복원·번역 (Claude / ChatGPT 호출, API 키 저장)
- `module/overlay.py` 번역 오버레이 창 관리 / `overlay/` 오버레이 창 (시스템 PySide6로 실행)
- `module/claude_code.py` 설치된 Claude Code(`claude` 명령) 호출
- `module/pipeline.py` 이미지 → (전처리) → OCR → 읽기 분석을 한 번에 처리
- `module/ocr_module.py`, `module/yomikata_module.py`, `module/dictionary_links.py`, `module/image_preprocesser.py` 기존 백엔드 (`image_preprocesser.py`는 전처리 단계별 함수)
