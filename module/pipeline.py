"""캡처 이미지 → (전처리) → OCR → 한자 읽기까지 한 번에 처리 (UI와 무관한 순수 처리 단계)"""
import base64
import io
from dataclasses import asdict

import cv2
import numpy as np
from PIL import Image

from module import image_preprocesser, ocr_module, yomikata_module, dictionary_links

# 전처리 기본값 (UI 초기값과 동일). 전처리는 OCR 엔진과 상관없이 켜고 끌 수 있음
DEFAULT_PREPROCESS = {
    "scale": 2,          # 확대 배율 (작은 글씨일수록 효과가 큼)
    "binarize": False,   # 적응형 이진화 결과(흑백)를 OCR에 넘길지 여부
    "crop": True,        # 이진화로 찾은 글자 영역만 잘라낼지 여부
    "blur": 9, "block_size": 7, "c": 4,  # 이진화 세부 값 (crop/binarize 중 하나라도 켜져 있을 때 사용)
}


def preprocess(pil_img: Image.Image, scale: int = 2, binarize: bool = False, crop: bool = True,
               blur: int = 9, block_size: int = 7, c: float = 4) -> Image.Image:
    """캡처 이미지 → OCR에 넘길 이미지. 확대 → (이진화) → (글자 영역 자르기) 순서"""
    upscaled = image_preprocesser.upscale(pil_img, scale) if scale != 1 else np.array(pil_img)
    if not (binarize or crop):
        return Image.fromarray(upscaled)
    binary = image_preprocesser.preprocess_adaptive(upscaled, 1, int(blur), int(block_size), float(c))
    # 이진화를 끄면 원본 색 이미지를 넘김 (RapidOCR/manga-ocr은 흑백보다 원본에서 더 잘 읽는 경우가 많음)
    target = cv2.cvtColor(binary, cv2.COLOR_GRAY2RGB) if binarize else upscaled
    if crop:
        min_x, min_y, max_x, max_y = image_preprocesser.get_crop_coords(binary)
        return image_preprocesser.get_cropped_image(target, min_x, min_y, max_x, max_y)
    return Image.fromarray(target)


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


def process_image(pil_img: Image.Image, engine: str = ocr_module.ENGINE_RAPID, preprocess_options: dict | None = None,
                  with_preview: bool = False) -> dict:
    """캡처 이미지 → (전처리) → OCR → 읽기 분석. UI에 그대로 보낼 수 있는 dict 반환: text, lines(단어 목록의 목록), preview(선택)

    :param preprocess_options: None이면 전처리를 건너뛰고 원본을 그대로 OCR. dict면 DEFAULT_PREPROCESS 위에 덮어써서 전처리
    """
    target_img = pil_img.convert("RGB")
    if preprocess_options is not None:
        target_img = preprocess(target_img, **{**DEFAULT_PREPROCESS, **preprocess_options})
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
