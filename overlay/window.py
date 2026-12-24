"""번역 오버레이 창 프로세스. module/overlay.py가 시스템 파이썬으로 실행함 (직접 실행하지 않음)

시스템의 layer-shell-qt와 버전이 맞아야 해서 .venv가 아닌 시스템 PySide6를 씀.
- 인자: 처음 상태 JSON {"moving", "options", "content"}
- 표준 입력: 바뀐 상태를 한 줄에 JSON 하나씩 {"options": …} / {"content": …}. 입력이 닫히면(앱 종료) 창도 닫힘
- 표준 출력: {"event": "ready", "screens": […]} / {"event": "finished", "x", "y"}
"""
import json
import os
import sys
from pathlib import Path

from PySide6.QtCore import QSocketNotifier, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine


def emit(event: str, **data):
    print(json.dumps({"event": event, **data}, ensure_ascii=False), flush=True)


def main() -> int:
    initial = json.loads(sys.argv[1])
    app = QGuiApplication(sys.argv[:1])
    engine = QQmlApplicationEngine()
    engine.setInitialProperties(initial)
    engine.load(QUrl.fromLocalFile(str(Path(__file__).with_name("Overlay.qml"))))
    if not engine.rootObjects():
        return 1
    window = engine.rootObjects()[0]
    window.finished.connect(lambda x, y: emit("finished", x=x, y=y))

    screens = app.screens()
    wanted = initial["options"].get("screen")
    window.setScreen(next((s for s in screens if s.name() == wanted), app.primaryScreen()))
    window.show()

    buffer = b""

    def on_input():
        nonlocal buffer
        chunk = os.read(0, 65536)
        if not chunk:
            app.quit()
            return
        *lines, buffer = (buffer + chunk).split(b"\n")
        for line in lines:
            for name, value in json.loads(line).items():
                window.setProperty(name, value)

    notifier = QSocketNotifier(0, QSocketNotifier.Type.Read)
    notifier.activated.connect(on_input)
    emit("ready", screens=[{"name": s.name(), "label": f"{s.name()} {s.model()}".strip()} for s in screens])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
