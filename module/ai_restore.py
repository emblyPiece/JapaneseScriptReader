"""AI 문장 복원·번역 (선택 기능): OCR이 잘못 읽거나 빠뜨린 글자를 AI(Claude 또는 ChatGPT)로 바로잡고, 원하면 번역까지 함

- API 키는 사용자가 직접 넣고, 이 PC의 설정 파일(~/.config/script-reader/ai.json, 본인만 읽기 가능)에만 저장됨.
  저장소(프로젝트 폴더)에는 저장하지 않음.
- AI에게는 "OCR 오류만 고치고 내용을 지어내지 말라"고 지시하고, 확신이 없으면 원문을 그대로 돌려받음.
- 번역은 복원과 같은 서비스·키·모델을 씀.
- 같은 문장은 다시 요청하지 않도록 최근 결과를 기억함.
"""
import importlib.util
import json
import os
import threading
from collections import OrderedDict
from pathlib import Path

PROVIDER_CLAUDE = "claude"
PROVIDER_OPENAI = "openai"
PROVIDERS = {
    # 서비스: (표시 이름, 필요한 파이썬 패키지, 기본 모델)
    PROVIDER_CLAUDE: ("Claude (Anthropic)", "anthropic", "claude-opus-5-5"),
    PROVIDER_OPENAI: ("ChatGPT (OpenAI)", "openai", ""),  # 기본 모델은 키로 받아온 모델 목록에서 고름
}
# 키 입력 화면에서 바로 고를 수 있는 Claude 모델 (모델 목록을 받아오기 전에도 보이도록)
CLAUDE_MODELS = ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]

SYSTEM_PROMPT = """너는 게임/비주얼 노벨 화면을 OCR로 읽은 일본어 대사를 교정한다.

할 일: OCR이 만든 오류만 고친다.
- 비슷하게 생긴 글자를 잘못 읽은 것 (예: ソ/ン, シ/ツ, 力/カ, 口/ロ, 一/ー, 夕/タ)
- 빠지거나 중복된 글자, 깨진 기호·문장부호, 대사 중간에 끼어든 의미 없는 문자
- 줄 끝에서 끊겨 글자 일부가 사라진 경우, 앞뒤 문맥으로 확실히 알 수 있는 글자만 채운다

하지 않을 일:
- 의역, 번역, 문체 변경, 설명 추가
- 화면에 없던 내용을 지어내서 문장을 이어 쓰기
- 확신이 없는 부분 고치기 (애매하면 원문 그대로 둔다)

줄바꿈은 원문과 같게 유지한다. 교정한 대사 본문만 출력하고 다른 말은 쓰지 않는다. 고칠 것이 없으면 원문을 그대로 출력한다."""

TRANSLATE_PROMPT = """너는 게임/비주얼 노벨 화면을 OCR로 읽은 일본어 대사를 {language}로 번역한다.

- 대사의 말투와 뉘앙스를 살려 자연스러운 {language} 문장으로 옮긴다.
- 인명·고유명사는 발음대로 옮긴다.
- 줄바꿈은 원문과 같게 유지한다.
- OCR 오류로 일부 글자가 깨져 있으면 문맥상 가장 그럴듯한 뜻으로 번역한다.
- 번역문만 출력하고 설명, 원문, 따옴표는 붙이지 않는다."""

# 번역할 수 있는 언어: 코드 → 프롬프트와 화면에 쓰는 이름
LANGUAGES = {
    "ko": "한국어",
    "en": "English",
    "zh-Hans": "简体中文",
    "zh-Hant": "繁體中文",
}
DEFAULT_LANGUAGE = "ko"

CONFIG_PATH = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "script-reader" / "ai.json"

_lock = threading.Lock()
_cache: OrderedDict = OrderedDict()
CACHE_MAX = 200


# ---------------------------------------------------------------- 설정 (API 키는 이 PC에만 저장)
def load_config() -> dict:
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data.setdefault("provider", PROVIDER_CLAUDE)
    data.setdefault("keys", {})
    data.setdefault("models", {})
    return data


def save_config(data: dict):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = CONFIG_PATH.with_suffix(".tmp")
    # 다른 사용자가 읽지 못하도록 처음부터 0600 권한으로 만듦
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CONFIG_PATH)


def key_hint(key: str) -> str:
    """화면에 보여줄 키 일부 (sk-ant-…abcd). 전체 키는 브라우저로 보내지 않음"""
    return f"{key[:6]}…{key[-4:]}" if len(key) > 12 else "저장됨"


def env_key(provider: str) -> str:
    return os.environ.get("ANTHROPIC_API_KEY" if provider == PROVIDER_CLAUDE else "OPENAI_API_KEY", "")


def public_config() -> dict:
    """UI에 보낼 설정. 키는 일부만"""
    cfg = load_config()
    providers = {}
    for p, (label, package, default_model) in PROVIDERS.items():
        key = cfg["keys"].get(p, "")
        providers[p] = {
            "label": label,
            "installed": importlib.util.find_spec(package) is not None,
            "package": package,
            "has_key": bool(key or env_key(p)),
            "key_hint": key_hint(key) if key else ("환경 변수" if env_key(p) else ""),
            "model": cfg["models"].get(p) or default_model,
        }
    return {"provider": cfg["provider"], "providers": providers, "claude_models": CLAUDE_MODELS,
            "languages": LANGUAGES, "default_language": DEFAULT_LANGUAGE}


def update_config(provider: str | None = None, api_key: str | None = None, model: str | None = None,
                  clear_key: bool = False) -> dict:
    cfg = load_config()
    if provider is not None:
        if provider not in PROVIDERS:
            raise ValueError(f"알 수 없는 AI 서비스: {provider}")
        cfg["provider"] = provider
    p = cfg["provider"]
    if clear_key:
        cfg["keys"].pop(p, None)
    elif api_key:
        cfg["keys"][p] = api_key.strip()
    if model is not None:
        cfg["models"][p] = model.strip()
    save_config(cfg)
    with _lock:
        _cache.clear()  # 키나 모델이 바뀌면 이전 결과는 버림
    return public_config()


# ---------------------------------------------------------------- 서비스별 호출
def _claude_client(key: str):
    import anthropic
    # 저장한 키가 없으면 SDK가 ANTHROPIC_API_KEY 환경 변수 등을 알아서 찾음
    return anthropic.Anthropic(api_key=key or None, timeout=60.0)


def _openai_client(key: str):
    import openai
    return openai.OpenAI(api_key=key or None, timeout=60.0)


def list_models(provider: str) -> list[str]:
    """키로 쓸 수 있는 모델 이름 목록 (모델 선택 칸에 보여줌)"""
    key = load_config()["keys"].get(provider, "")
    if provider == PROVIDER_CLAUDE:
        ids = [m.id for m in _claude_client(key).models.list()]
        return [m for m in CLAUDE_MODELS if m in ids] + [m for m in ids if m not in CLAUDE_MODELS]
    ids = sorted((m.id for m in _openai_client(key).models.list()), reverse=True)
    # 대화용 모델만 (gpt-…, o…) 남기고 음성·이미지·임베딩 전용 모델은 뺌
    skip = ("audio", "realtime", "tts", "transcribe", "image", "embedding", "search", "moderation", "instruct")
    return [m for m in ids if (m.startswith("gpt-") or m[:1] == "o" and m[1:2].isdigit()) and not any(s in m for s in skip)]


def _ask_claude(system: str, text: str, key: str, model: str) -> str | None:
    """거절당하면 None"""
    client = _claude_client(key)
    common = dict(
        model=model,
        max_tokens=4096,
        system=system,
        messages=[{"role": "user", "content": text}],
        output_config={"effort": "low"},  # 짧은 교정·번역 작업이라 깊게 생각할 필요 없음 → 빠르고 저렴하게
    )
    if model.startswith(("claude-opus-5", "claude-sonnet-5-5")):
        # 안전 필터가 거절하면 서버가 다른 모델로 자동으로 다시 시도
        response = client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **common)
    else:
        response = client.messages.create(**common)
    if response.stop_reason == "refusal":
        return None
    return "".join(b.text for b in response.content if b.type == "text").strip()


def _ask_openai(system: str, text: str, key: str, model: str) -> str | None:
    response = _openai_client(key).chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": text}],
    )
    return (response.choices[0].message.content or "").strip()


def _ask(task: str, system: str, text: str) -> str | None:
    """설정된 서비스·모델로 요청. task는 캐시를 작업별로 나누는 이름. 키가 없거나 모델이 정해지지 않았으면 ValueError"""
    cfg = load_config()
    provider = cfg["provider"]
    key = cfg["keys"].get(provider, "") or env_key(provider)
    model = cfg["models"].get(provider) or PROVIDERS[provider][2]
    if not key:
        raise ValueError("AI API 키가 없습니다. 설정의 'AI 문장 복원·번역'에서 키를 넣어 주세요.")
    if not model:
        raise ValueError("AI 모델을 골라 주세요.")

    cache_key = (task, provider, model, text)
    with _lock:
        if cache_key in _cache:
            _cache.move_to_end(cache_key)
            return _cache[cache_key]
    answer = (_ask_claude if provider == PROVIDER_CLAUDE else _ask_openai)(system, text, key, model)
    with _lock:
        _cache[cache_key] = answer
        while len(_cache) > CACHE_MAX:
            _cache.popitem(last=False)
    return answer


def restore(text: str) -> str:
    """OCR 문장 → 교정한 문장. 거절당하거나 빈 응답이면 원문 그대로"""
    return _ask("restore", SYSTEM_PROMPT, text) or text


def translate(text: str, language: str = DEFAULT_LANGUAGE) -> str:
    """일본어 문장 → language로 번역한 문장. 거절당하거나 빈 응답이면 ValueError"""
    if language not in LANGUAGES:
        raise ValueError(f"알 수 없는 번역 언어: {language}")
    answer = _ask(f"translate:{language}", TRANSLATE_PROMPT.format(language=LANGUAGES[language]), text)
    if not answer:
        raise ValueError("AI가 이 문장을 번역하지 않았습니다.")
    return answer
