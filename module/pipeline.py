"""캡처 이미지 → (전처리) → OCR → 한자 읽기까지 한 번에 처리 (UI와 무관한 순수 처리 단계)"""
import base64
import io
from dataclasses import asdict

from PIL import Image

from module import image_preprocesser, ocr_module, yomikata_module, dictionary_links

# 전처리 기본값 (UI 초기값과 동일). 전처리는 OCR 엔진과 상관없이 켜고 끌 수 있고,
# 단계마다 따로 켜고 끔. 실행 순서: 확대 → 글자 색 추출 → 흑백 → 색 반전 → 노이즈 제거 → 이진화 → 글자 영역 자르기
DEFAULT_PREPROCESS = {
    "scale": 2,                 # 확대 배율 (1이면 확대 안 함)
    "color_filter": False,      # 글자 색 추출: text_color인 픽셀만 검정, 나머지는 흰색
    "text_color": "#ffffff",    #   └ 글자 색 (#RRGGBB)
    "color_tolerance": 30,      #   └ 허용 오차 (R, G, B 각각의 최대 차이. 0이면 정확히 같은 색만)
    "grayscale": False,         # 흑백(회색조) 변환
    "invert": False,            # 색 반전
    "denoise": False,           # 노이즈 제거(가우시안 블러)
    "blur": 3,                  #   └ 블러 크기 (홀수)
    "binarize": image_preprocesser.BINARIZE_NONE,  # 이진화 방식: none / fixed / otsu / adaptive
    "threshold": 150,           #   └ fixed: 임계값 (0~255)
    "block_size": 11, "c": 3,   #   └ adaptive: 주변 영역 크기(홀수), 임계값에서 뺄 값
    "crop": False,              # 글자 영역만 잘라내기
    "pad_x": 15, "pad_y": 15,   #   └ 잘라낸 글자 영역 바깥에 남길 가로/세로 여백 (확대 후 이미지 기준 픽셀)
}


def preprocess(pil_img: Image.Image, scale: int = 2, color_filter: bool = False, text_color: str = "#ffffff",
               color_tolerance: int = 30, grayscale: bool = False, invert: bool = False,
               denoise: bool = False, blur: int = 3, binarize: str = image_preprocesser.BINARIZE_NONE,
               threshold: int = 150, block_size: int = 11, c: float = 3, crop: bool = False,
               pad_x: int = 15, pad_y: int = 15) -> Image.Image:
    """캡처 이미지 → OCR에 넘길 이미지. 켜진 단계만 위 순서대로 실행"""
    if binarize not in image_preprocesser.BINARIZE_METHODS:
        raise ValueError(f"알 수 없는 이진화 방식: {binarize}")
    arr = image_preprocesser.upscale(pil_img, scale)
    if color_filter:
        # 원래 색을 봐야 하므로 흑백 변환 등 다른 단계보다 먼저 실행
        arr = image_preprocesser.extract_color(arr, image_preprocesser.parse_hex_color(text_color), color_tolerance)
    if grayscale:
        arr = image_preprocesser.to_grayscale(arr)
    if invert:
        arr = image_preprocesser.invert(arr)
    if denoise:
        arr = image_preprocesser.denoise(arr, blur)
    if binarize == image_preprocesser.BINARIZE_FIXED:
        arr = image_preprocesser.binarize_fixed(arr, threshold)
    elif binarize == image_preprocesser.BINARIZE_OTSU:
        arr = image_preprocesser.binarize_otsu(arr)
    elif binarize == image_preprocesser.BINARIZE_ADAPTIVE:
        arr = image_preprocesser.binarize_adaptive(arr, block_size, c)
    if crop:
        arr = image_preprocesser.crop_to_text(arr, pad_x, pad_y)
    # OCR 엔진들은 RGB 이미지를 기대하므로 흑백이면 3채널로 되돌림
    return Image.fromarray(arr).convert("RGB")


def word_to_dict(w: yomikata_module.Word) -> dict:
    d = asdict(w)
    if w.has_kanji:
        # 활용형(行き)이 아니라 사전형(行く)으로 검색해야 사전에서 바로 찾아짐
        d["links"] = dictionary_links.get_all_urls(w.lemma)
    return d


def to_png_base64(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def analyze_lines(text: str) -> list[list[dict]]:
    """문장 → 줄마다 단어(읽기, 사전 링크 포함) 목록"""
    lines, current = [], []
    for w in yomikata_module.analyze(text):
        if w.surface == "\n":
            lines.append(current)
            current = []
        else:
            current.append(word_to_dict(w))
    if current:
        lines.append(current)
    return lines


def prepare_image(pil_img: Image.Image, preprocess_options: dict | None = None) -> Image.Image:
    """캡처 이미지 → OCR에 실제로 넘길 이미지. preprocess_options가 None이면 전처리를 건너뜀"""
    img = pil_img.convert("RGB")
    if preprocess_options is None:
        return img
    return preprocess(img, **{**DEFAULT_PREPROCESS, **preprocess_options})


def process_image(pil_img: Image.Image, engine: str = ocr_module.ENGINE_RAPID, preprocess_options: dict | None = None,
                  with_preview: bool = False) -> dict:
    """캡처 이미지 → (전처리) → OCR → 읽기 분석. UI에 그대로 보낼 수 있는 dict 반환: text, lines(단어 목록의 목록), preview(선택)

    :param preprocess_options: None이면 전처리를 건너뛰고 원본을 그대로 OCR. dict면 DEFAULT_PREPROCESS 위에 덮어써서 전처리
    """
    return recognize(prepare_image(pil_img, preprocess_options), engine, with_preview)


def recognize(target_img: Image.Image, engine: str = ocr_module.ENGINE_RAPID, with_preview: bool = False) -> dict:
    """prepare_image를 거친 이미지 → OCR → 읽기 분석. 반환값은 process_image와 같음"""
    text = ocr_module.get_text(target_img, engine=engine)

    result = {"text": text, "lines": analyze_lines(text)}
    if with_preview:
        result["preview"] = to_png_base64(target_img)
    return result
