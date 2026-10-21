import importlib.util
import os
import numpy as np
from PIL import Image

ENGINE_RAPID = "RapidOCR"
ENGINE_MANGA = "manga-ocr"
ENGINE_TESSERACT = "Tesseract"
ENGINES = [ENGINE_RAPID, ENGINE_MANGA, ENGINE_TESSERACT]

tesseract_cmd_path: str | None = "C:/Program Files/Tesseract-OCR/tesseract.exe"

_rapid_engine = None
_manga_engine = None


def _get_rapid_engine():
    """RapidOCR(PaddleOCR 모델 + onnxruntime)는 로딩이 느려서 처음 사용할 때 한 번만 생성"""
    global _rapid_engine
    if _rapid_engine is None:
        from rapidocr import RapidOCR, LangRec
        # 일본어 인식 모델 사용 (첫 실행 시 모델 파일을 자동으로 내려받음)
        _rapid_engine = RapidOCR(params={"Rec.lang_type": LangRec.JAPAN})
    return _rapid_engine


def _get_manga_engine():
    """manga-ocr(PyTorch 모델)도 로딩이 느려서 처음 사용할 때 한 번만 생성 (첫 실행 시 모델 약 400MB 다운로드)"""
    global _manga_engine
    if _manga_engine is None:
        try:
            from manga_ocr import MangaOcr
        except ImportError as e:
            raise RuntimeError("manga-ocr가 설치되어 있지 않습니다. README의 'manga-ocr 설치'를 참고하세요.") from e
        _manga_engine = MangaOcr()
    return _manga_engine


def is_available(engine: str) -> bool:
    """설치되지 않은 선택 엔진은 UI에서 고를 수 없게 표시하기 위해 사용 (모듈을 실제로 불러오지는 않음)"""
    if engine == ENGINE_MANGA:
        return importlib.util.find_spec("manga_ocr") is not None
    if engine == ENGINE_TESSERACT:
        return importlib.util.find_spec("pytesseract") is not None
    return True


def _load_image(image: Image.Image | np.ndarray | str) -> Image.Image:
    # 이미지 파일 경로(str)가 입력된 경우 PIL Image로 로드
    if isinstance(image, str):
        if not os.path.exists(image):
            raise FileNotFoundError(f"이미지 파일을 찾을 수 없습니다: {image}")
        image = Image.open(image)
    if isinstance(image, np.ndarray):
        image = Image.fromarray(image)
    return image.convert("RGB")


def get_text(
        image: Image.Image | np.ndarray | str,
        engine: str = ENGINE_RAPID,
        is_vertical: bool = False,
        psm: int = 6,
) -> str:
    """PIL Image 객체 또는 이미지 경로를 입력받아 일본어 텍스트를 추출합니다.

    :param image: PIL.Image 객체 / numpy 배열 / 이미지 파일 경로 (str)
    :param engine: ENGINE_RAPID (기본, 게임 화면처럼 배경이 복잡해도 잘 읽음)
                   또는 ENGINE_MANGA (RapidOCR로 글자 줄 위치만 찾고, 각 줄을 manga-ocr로 읽음)
                   또는 ENGINE_TESSERACT (깨끗한 단색 배경에서 빠름)
    :param is_vertical: 세로쓰기 여부 (Tesseract 전용: jpn_vert)
    :param psm: Page Segmentation Mode (Tesseract 전용)
    :return: 인식된 일본어 텍스트 (줄 단위)
    """
    image = _load_image(image)
    if engine == ENGINE_RAPID:
        return _get_text_rapid(image)
    if engine == ENGINE_MANGA:
        return _get_text_manga(image)
    return _get_text_tesseract(image, is_vertical, psm)


def _group_lines(boxes: np.ndarray, vertical: bool = False) -> list[np.ndarray]:
    """글자 박스들을 줄 단위로 묶어서 읽는 순서대로 반환 (각 원소는 그 줄에 속한 박스 인덱스 배열)

    RapidOCR은 한 줄을 여러 조각으로 나눠 반환할 수 있으므로, 같은 줄(가로쓰기면 세로 위치, 세로쓰기면 가로 위치가 비슷한)끼리 합침.
    가로쓰기는 위→아래, 줄 안은 왼쪽→오른쪽 / 세로쓰기는 오른쪽→왼쪽, 줄 안은 위→아래.
    """
    axis, cross = (0, 1) if vertical else (1, 0)
    centers = boxes[:, :, axis].mean(axis=1)
    starts = boxes[:, :, cross].min(axis=1)
    sizes = np.ptp(boxes[:, :, axis], axis=1)
    order = sorted(range(len(boxes)), key=lambda i: (-centers[i] if vertical else centers[i], starts[i]))

    lines: list[list[int]] = []
    for i in order:
        if lines and abs(centers[lines[-1][0]] - centers[i]) < sizes[i] * 0.5:
            lines[-1].append(i)
        else:
            lines.append([i])
    return [np.array(sorted(line, key=lambda i: starts[i])) for line in lines]


def _is_vertical(boxes: np.ndarray) -> bool:
    widths = np.ptp(boxes[:, :, 0], axis=1)
    heights = np.ptp(boxes[:, :, 1], axis=1)
    return bool(np.median(heights) > np.median(widths) * 1.5)


def _get_text_rapid(image: Image.Image) -> str:
    # RapidOCR은 호출 인자(use_rec 등)를 엔진에 계속 저장하므로, manga-ocr 쪽에서 끈 단계를 매번 명시적으로 켬
    result = _get_rapid_engine()(np.array(image), use_det=True, use_cls=True, use_rec=True)
    if not result.txts:
        return ""
    lines = _group_lines(np.array(result.boxes))
    return "\n".join("".join(result.txts[i] for i in line) for line in lines)


def _get_text_manga(image: Image.Image, padding: int = 4) -> str:
    # manga-ocr은 글자 위치를 찾는 기능이 없고, 글자가 없는 이미지에서도 문장을 지어낼 수 있음.
    # 그래서 RapidOCR의 검출 단계(인식 X)로 줄 위치를 먼저 찾고, 줄마다 잘라서 manga-ocr에 넘김
    det = _get_rapid_engine()(np.array(image), use_rec=False, use_cls=False)
    if det.boxes is None or len(det.boxes) == 0:
        return ""
    boxes = np.array(det.boxes)
    mocr = _get_manga_engine()
    texts = []
    for line in _group_lines(boxes, vertical=_is_vertical(boxes)):
        pts = boxes[line].reshape(-1, 2)
        left, top = np.maximum(pts.min(axis=0) - padding, 0).astype(int)
        right, bottom = np.minimum(pts.max(axis=0) + padding, image.size).astype(int)
        if right - left < 4 or bottom - top < 4:
            continue
        text = mocr(image.crop((left, top, right, bottom)))
        if text:
            texts.append(text)
    return "\n".join(texts)


def _get_text_tesseract(image: Image.Image, is_vertical: bool, psm: int) -> str:
    import pytesseract
    if tesseract_cmd_path and os.path.exists(tesseract_cmd_path):
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd_path

    # 언어 모델 선택 (세로쓰기 vs 가로쓰기)
    lang = "jpn_vert" if is_vertical else "jpn"

    # --psm: 이미지 레이아웃 분석 모드 / --oem 3: LSTM 엔진
    config = f"--oem 3 --psm {psm}"

    try:
        text = pytesseract.image_to_string(image, lang=lang, config=config)
        # Tesseract는 일본어 글자 사이에 공백을 넣는 경우가 있어 제거
        return "\n".join(line.replace(" ", "") for line in text.strip().splitlines() if line.strip())
    except pytesseract.TesseractError as e:
        print(
            f"[OCR Error] Tesseract 실행 중 오류가 발생했습니다. 언어 팩(jpn/jpn_vert)이 설치되어 있는지 확인하세요."
        )
        raise e
