"""캡처 이미지 → OCR → 한자 읽기까지 한 번에 처리 (UI와 무관한 순수 처리 단계)"""
import base64
import io
from dataclasses import asdict

from PIL import Image

from module import image_preprocesser, ocr_module, yomikata_module, dictionary_links

# Tesseract 전처리 기본값 (UI 슬라이더 초기값과 동일)
DEFAULT_PARAMS = {"scale": 2, "blur": 9, "block_size": 7, "c": 4}


def prepare_image(pil_img: Image.Image, engine: str, scale: int, blur: int, block_size: int, c: float) -> Image.Image:
    if engine != ocr_module.ENGINE_TESSERACT:
        # RapidOCR은 자체적으로 글자 영역을 찾으므로 원본 그대로 사용
        return pil_img
    # Tesseract는 전처리(확대 + 이진화로 글자 영역 잘라내기)가 있어야 인식률이 올라감
    upscaled = image_preprocesser.upscale(pil_img, scale)
    preprocessed = image_preprocesser.preprocess_adaptive(upscaled, 1, int(blur), int(block_size), float(c))
    min_x, min_y, max_x, max_y = image_preprocesser.get_crop_coords(preprocessed)
    return image_preprocesser.get_cropped_image(upscaled, min_x, min_y, max_x, max_y)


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


def process_image(pil_img: Image.Image, engine: str = ocr_module.ENGINE_RAPID, with_preview: bool = False,
                  **params) -> dict:
    """UI에 그대로 보낼 수 있는 dict 반환: text, lines(단어 목록의 목록), preview(선택)"""
    p = {**DEFAULT_PARAMS, **params}
    target_img = prepare_image(pil_img.convert("RGB"), engine, p["scale"], p["blur"], p["block_size"], p["c"])
    text = ocr_module.get_text(target_img, engine=engine)

    lines, current = [], []
    for w in yomikata_module.analyze(text):
        if w.surface == "\n":
            lines.append(current)
            current = []
        else:
            current.append(word_to_dict(w))
    if current:
        lines.append(current)

    result = {"text": text, "lines": lines}
    if with_preview:
        result["preview"] = to_png_base64(target_img)
    return result
