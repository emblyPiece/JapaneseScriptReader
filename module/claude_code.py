"""이 PC에 설치된 Claude Code(claude 명령)로 요청 보내기

API 키 대신 Claude Code에 로그인된 계정을 씀. 파일 읽기·명령 실행 같은 도구는 모두 끄고, 넘겨준 글과 이미지에만 답하게 함.
"""
import base64
import io
import json
import os
import shutil
import subprocess
from pathlib import Path

from PIL import Image

TIMEOUT = 90          # 초
MAX_IMAGE_SIDE = 2000  # 이보다 큰 이미지는 줄여서 보냄 (픽셀)


def is_installed() -> bool:
    return shutil.which("claude") is not None


def _env() -> dict:
    # API 키가 환경 변수에 있으면 로그인 계정 대신 API 요금이 나가므로 뺌.
    # CLAUDE_CODE_*는 다른 Claude Code 안에서 이 앱을 실행했을 때 물려받는 값이라 뺌 (로그인 토큰은 유지)
    return {k: v for k, v in os.environ.items()
            if k == "CLAUDE_CODE_OAUTH_TOKEN" or not (k == "CLAUDECODE" or k.startswith(("CLAUDE_CODE_", "ANTHROPIC_")))}


def _image_block(image: Image.Image) -> dict:
    img = image.convert("RGB")
    img.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    data = base64.b64encode(buf.getvalue()).decode("ascii")
    return {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": data}}


def ask(system: str, text: str, model: str, image: Image.Image | None = None, schema: dict | None = None) -> str | dict:
    """답변 문자열을 반환. schema를 주면 그 형식의 dict를 반환. 실패하면 이유를 담은 ValueError"""
    exe = shutil.which("claude")
    if exe is None:
        raise ValueError("claude 명령을 찾을 수 없습니다. Claude Code를 설치해 주세요.")
    cmd = [exe, "-p", "--safe-mode", "--tools", "", "--no-session-persistence", "--model", model, "--effort", "low",
           "--system-prompt", system, "--input-format", "stream-json", "--output-format", "stream-json", "--verbose"]
    if schema:
        cmd += ["--json-schema", json.dumps(schema)]
    content = [_image_block(image)] if image is not None else []
    content.append({"type": "text", "text": text})
    message = json.dumps({"type": "user", "message": {"role": "user", "content": content}}, ensure_ascii=False)
    try:
        proc = subprocess.run(cmd, input=message + "\n", capture_output=True, encoding="utf-8", errors="replace",
                              env=_env(), cwd=Path.home(), timeout=TIMEOUT)
    except subprocess.TimeoutExpired as e:
        raise ValueError(f"Claude Code가 {TIMEOUT}초 안에 답하지 않았습니다.") from e

    result = None
    for line in proc.stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") == "result":
            result = event
    if result is None or result.get("is_error"):
        reason = str((result or {}).get("result") or proc.stderr.strip()[-300:] or f"종료 코드 {proc.returncode}")
        if "login" in reason.lower():
            reason += " (터미널에서 claude auth login으로 로그인해 주세요)"
        raise ValueError(f"Claude Code: {reason}")
    if schema:
        answer = result.get("structured_output")
        if not isinstance(answer, dict):
            raise ValueError("Claude Code가 정해진 형식으로 답하지 않았습니다.")
        return answer
    return str(result.get("result") or "").strip()
