"""번역 오버레이 창 관리: 창 프로세스(overlay/window.py)를 켜고 끄고, 번역문과 옵션을 전달하고, 옵션을 저장

KDE Wayland 기준. 시스템 패키지 pyside6, layer-shell-qt가 필요함.
"""
import json
import os
import re
import subprocess
import tempfile
import threading
from pathlib import Path

SYSTEM_PYTHON = "/usr/bin/python3"
WINDOW_SCRIPT = Path(__file__).resolve().parent.parent / "overlay" / "window.py"
CONFIG_PATH = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "script-reader" / "overlay.json"
START_TIMEOUT = 15  # 초

DEFAULT_OPTIONS = {
    "opacity": 70,         # 배경 불투명도 (0~100). 글자는 항상 선명함
    "fontSize": 28,
    "color": "#ffffff",
    "width": 60,           # 최대 너비 (화면 너비의 %)
    "showOriginal": False,
    "screen": "",          # 모니터 이름 (빈 문자열이면 주 모니터)
    "x": 0.5, "y": 0.92,   # 상자 가운데 가로 위치, 아래쪽 세로 위치 (화면 크기 대비 비율)
}
RANGES = {"opacity": (0, 100), "fontSize": (12, 96), "width": (20, 100), "x": (0, 1), "y": (0, 1)}
EMPTY_CONTENT = {"text": "", "stale": False, "status": "", "error": False, "original": ""}

_lock = threading.RLock()
_proc: subprocess.Popen | None = None
_moving = False
_content = dict(EMPTY_CONTENT)
_screens: list[dict] = []


def _clean(options: dict) -> dict:
    """아는 옵션만 남기고 범위를 맞춤"""
    out = {}
    for k, default in DEFAULT_OPTIONS.items():
        if k not in options:
            continue
        v = options[k]
        if k in RANGES:
            low, high = RANGES[k]
            v = min(high, max(low, type(default)(v)))
        elif k == "color":
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(v)):
                raise ValueError(f"색은 #RRGGBB 형식이어야 합니다: {v}")
        else:
            v = type(default)(v)
        out[k] = v
    return out


def load_options() -> dict:
    try:
        return {**DEFAULT_OPTIONS, **_clean(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))}
    except (OSError, ValueError, TypeError, AttributeError):
        return dict(DEFAULT_OPTIONS)


def _save_options(options: dict):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(options, ensure_ascii=False, indent=2), encoding="utf-8")


def is_open() -> bool:
    return _proc is not None and _proc.poll() is None


def status() -> dict:
    with _lock:
        return {"open": is_open(), "moving": is_open() and _moving, "options": load_options(), "screens": _screens}


def _send(**message):
    if not is_open():
        return
    try:
        _proc.stdin.write(json.dumps(message, ensure_ascii=False).encode("utf-8") + b"\n")
        _proc.stdin.flush()
    except OSError:
        pass  # 창이 막 닫힘


def _stop():
    global _proc
    proc, _proc = _proc, None
    if proc is None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    try:
        proc.stdin.close()
    except OSError:
        pass


def _start(moving: bool):
    """창을 (다시) 띄움. 마우스를 받을지는 창을 만들 때 정해지므로 위치 옮기기를 켜고 끌 때도 다시 띄움"""
    global _proc, _moving, _screens
    if not os.environ.get("WAYLAND_DISPLAY"):
        raise ValueError("오버레이는 Wayland 화면에서만 쓸 수 있습니다.")
    _stop()
    initial = {"moving": moving, "options": load_options(), "content": _content}
    # 가상환경이나 PyCharm이 넣은 파이썬·Qt 설정이 시스템 PySide6에 섞이지 않게 함
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "QT_PLUGIN", "QML")) and k != "VIRTUAL_ENV"}
    env["QT_QPA_PLATFORM"] = "wayland"
    errors = tempfile.TemporaryFile()
    try:
        proc = subprocess.Popen([SYSTEM_PYTHON, "-I", str(WINDOW_SCRIPT), json.dumps(initial, ensure_ascii=False)],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors, env=env)
    except OSError as e:
        raise ValueError(f"시스템 파이썬({SYSTEM_PYTHON})을 실행할 수 없습니다: {e}") from e
    _proc, _moving = proc, moving
    ready = threading.Event()
    threading.Thread(target=_read_events, args=(proc, ready), daemon=True).start()
    ready.wait(START_TIMEOUT)
    if proc.poll() is not None or not ready.is_set():
        _stop()
        errors.seek(0)
        detail = errors.read().decode("utf-8", "replace").strip()[-300:]
        raise ValueError("오버레이 창을 띄우지 못했습니다. 시스템 패키지 pyside6, layer-shell-qt가 필요합니다. " + detail)


def _read_events(proc: subprocess.Popen, ready: threading.Event):
    global _screens
    for line in proc.stdout:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("event") == "ready":
            _screens = event["screens"]
            ready.set()
        elif event.get("event") == "finished":
            with _lock:
                if proc is not _proc:
                    return
                _save_options({**load_options(), **_clean({"x": event["x"], "y": event["y"]})})
                try:
                    _start(moving=False)
                except ValueError as e:
                    print(f"[오버레이] {e}")
            return
    ready.set()  # 준비되기 전에 끝났으면 기다리지 않게 함


def update(data: dict) -> dict:
    """UI 요청 처리. open: 켜기/끄기, move: 위치 옮기기, options: 바뀐 옵션, content: 보여줄 글"""
    global _content
    with _lock:
        if "content" in data:
            _content = {k: type(v)(data["content"].get(k) or v) for k, v in EMPTY_CONTENT.items()}
            _send(content=_content)
        if "options" in data:
            old = load_options()
            options = {**old, **_clean(data["options"])}
            _save_options(options)
            if options["screen"] != old["screen"] and is_open():
                _start(_moving)
            else:
                _send(options=options)
        if data.get("open") is False:
            _stop()
        elif data.get("move"):
            _start(moving=True)
        elif data.get("open") and not is_open():
            _start(moving=False)
        return status()
