"""브라우저 UI용 로컬 서버 (파이썬 표준 라이브러리만 사용)

화면 캡처는 브라우저가 담당하고(화면 공유), 서버는 받은 이미지를 OCR → 읽기 분석해서 JSON으로 돌려줌.
127.0.0.1에만 열리므로 같은 컴퓨터에서만 접속 가능.
"""
import hashlib
import io
import json
import mimetypes
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from PIL import Image

from module import ocr_module, dictionary_links, pipeline, ai_restore, overlay

WEB_DIR = Path(__file__).resolve().parent / "web"
MAX_UPLOAD = 30 * 1024 * 1024

# OCR 엔진은 동시에 여러 요청을 처리하지 않도록 한 번에 하나씩만 실행
_ocr_lock = threading.Lock()
_last = {"key": None, "ocr_key": None}  # 마지막으로 인식한 요청(원본+설정)과 OCR에 들어간 이미지


def parse_preprocess(query: dict) -> dict | None:
    """?pre=1&scale=2&grayscale=1&binarize=otsu... → 전처리 옵션 dict. pre=1이 아니면 None(전처리 건너뜀)"""
    if query.get("pre") != "1":
        return None
    options = {}
    for k, default in pipeline.DEFAULT_PREPROCESS.items():
        if k not in query:
            continue
        if isinstance(default, bool):
            options[k] = query[k] == "1"
        elif isinstance(default, str):
            options[k] = query[k]  # 잘못된 값은 pipeline.preprocess에서 오류로 알려줌
        else:
            options[k] = int(query[k])
    return options


def run_ocr(image_bytes: bytes, query: dict) -> dict:
    engine = query.get("engine", ocr_module.ENGINE_RAPID)
    if engine not in ocr_module.ENGINES:
        raise ValueError(f"알 수 없는 OCR 엔진: {engine}")
    options = parse_preprocess(query)
    with_preview = query.get("preview") == "1"

    # 화면이 바뀌지 않았고 설정도 같으면 다시 인식하지 않음
    key = hashlib.md5(image_bytes + repr((engine, options, with_preview)).encode()).digest()
    with _ocr_lock:
        if query.get("force") != "1" and key == _last["key"]:
            return {"unchanged": True}
        started = time.perf_counter()
        img = pipeline.prepare_image(Image.open(io.BytesIO(image_bytes)), options)
        # 원본은 달라도(배경 움직임 등) 전처리 결과가 같으면 OCR 결과도 같으므로 건너뜀
        ocr_key = hashlib.md5(img.tobytes() + repr((img.size, engine, with_preview)).encode()).digest()
        if query.get("force") != "1" and ocr_key == _last["ocr_key"]:
            _last["key"] = key
            return {"unchanged": True}
        result = pipeline.recognize(img, engine, with_preview)
        result["elapsed_ms"] = round((time.perf_counter() - started) * 1000)
        _last.update(key=key, ocr_key=ocr_key)
        return result


def call_ai(func, *args):
    try:
        return func(*args)
    except Exception as e:
        # 키가 틀렸을 때 등은 SDK마다 예외 이름이 같음 (anthropic/openai 모두 AuthenticationError)
        if type(e).__name__ == "AuthenticationError":
            raise ValueError("AI API 키가 올바르지 않습니다. 키를 다시 확인해 주세요.") from e
        raise


def run_restore(text: str) -> dict:
    """OCR 문장 → AI로 교정한 문장과 그 읽기 분석"""
    restored = call_ai(ai_restore.restore, text)
    return {"text": restored, "original": text, "changed": restored != text, "lines": pipeline.analyze_lines(restored)}


def run_translate(text: str, language: str) -> dict:
    """일본어 문장 → AI 번역"""
    return {"text": call_ai(ai_restore.translate, text, language), "language": language}


def run_read_image(image_bytes: bytes, language: str | None) -> dict:
    """캡처 이미지 → AI가 직접 읽은 문장과 그 읽기 분석, 번역(language가 있을 때)"""
    result = ai_restore.read_image(Image.open(io.BytesIO(image_bytes)), language)
    return {**result, "language": language, "lines": pipeline.analyze_lines(result["text"])}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass  # 1초마다 들어오는 요청 로그로 콘솔이 넘치지 않도록 끔

    def send_json(self, data: dict, status: int = 200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/config":
            return self.send_json({
                "engines": ocr_module.ENGINES,
                "available": {e: ocr_module.is_available(e) for e in ocr_module.ENGINES},
                "dictionaries": list(dictionary_links.DICTIONARIES),
                "preprocess_defaults": pipeline.DEFAULT_PREPROCESS,
            })
        if path == "/api/overlay":
            return self.send_json(overlay.status())
        if path == "/api/ai":
            return self.send_json(ai_restore.public_config())
        if path == "/api/ai/models":
            provider = parse_qs(urlparse(self.path).query).get("provider", [ai_restore.PROVIDER_CLAUDE])[0]
            try:
                return self.send_json({"models": ai_restore.list_models(provider)})
            except Exception as e:
                return self.send_json({"error": f"{type(e).__name__}: {e}"}, 400)
        file = (WEB_DIR / ("index.html" if path == "/" else path.lstrip("/"))).resolve()
        if not file.is_file() or WEB_DIR not in file.parents:
            return self.send_error(404)
        body = file.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", (mimetypes.guess_type(file.name)[0] or "application/octet-stream")
                         + ("; charset=utf-8" if file.suffix in (".html", ".js", ".css") else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self) -> dict:
        # JSON으로만 받음: 다른 웹사이트가 이 로컬 서버로 몰래 요청을 보내면 브라우저가 사전 확인(CORS) 단계에서 막음
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            raise ValueError("JSON 요청만 받습니다.")
        length = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(min(length, 1024 * 1024)) or b"{}")

    def do_POST(self):
        url = urlparse(self.path)
        if url.path in ("/api/ai", "/api/restore", "/api/translate", "/api/overlay"):
            try:
                data = self.read_json()
                if url.path == "/api/ai":
                    return self.send_json(ai_restore.update_config(
                        data.get("provider"), data.get("api_key"), data.get("model"), bool(data.get("clear_key")),
                        data.get("translator"), data.get("plamo_url")))
                if url.path == "/api/overlay":
                    return self.send_json(overlay.update(data))
                if url.path == "/api/translate":
                    return self.send_json(run_translate(str(data.get("text", "")),
                                                        str(data.get("language") or ai_restore.DEFAULT_LANGUAGE)))
                return self.send_json(run_restore(str(data.get("text", ""))))
            except Exception as e:
                traceback.print_exc()
                return self.send_json({"error": f"{e}" if isinstance(e, ValueError) else f"{type(e).__name__}: {e}"}, 400)
        if url.path not in ("/api/ocr", "/api/read-image"):
            return self.send_error(404)
        length = int(self.headers.get("Content-Length") or 0)
        if not 0 < length <= MAX_UPLOAD:
            return self.send_json({"error": "이미지가 비어 있거나 너무 큽니다."}, 400)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/api/read-image":
            # 이미지 형식으로만 받음: read_json과 같은 이유로, 다른 웹사이트가 몰래 요청을 보내 사용량을 쓰지 못하게 함
            if not (self.headers.get("Content-Type") or "").startswith("image/"):
                return self.send_json({"error": "이미지 요청만 받습니다."}, 400)
            try:
                return self.send_json(run_read_image(self.rfile.read(length), query.get("language")))
            except Exception as e:
                traceback.print_exc()
                return self.send_json({"error": f"{e}" if isinstance(e, ValueError) else f"{type(e).__name__}: {e}"}, 400)
        try:
            self.send_json(run_ocr(self.rfile.read(length), query))
        except Exception as e:
            traceback.print_exc()
            self.send_json({"error": f"{type(e).__name__}: {e}"}, 500)


def warm_up():
    """RapidOCR 모델 로딩은 몇 초 걸리므로 서버 시작 직후 미리 불러둠 (첫 인식 요청과 겹치지 않도록 잠금 사용)"""
    with _ocr_lock:
        ocr_module._get_rapid_engine()


def serve(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    return server
