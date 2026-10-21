"""Script Reader 실행: 로컬 서버를 띄우고 기본 브라우저로 UI를 엽니다.

사용법: python main.py [--port 8765] [--no-browser]
"""
import argparse
import threading
import webbrowser

from web_server import serve, warm_up

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Script Reader")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true", help="브라우저를 자동으로 열지 않음")
    args = parser.parse_args()

    server = serve(port=args.port)
    url = f"http://localhost:{args.port}/"
    print(f"Script Reader 실행 중: {url}  (종료: Ctrl+C)")

    threading.Thread(target=warm_up, daemon=True).start()
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n종료합니다.")
