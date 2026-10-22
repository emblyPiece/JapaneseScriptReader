"""이미지 전처리 단계들. 단계마다 함수 하나씩이고, 어떤 단계를 쓸지는 pipeline.preprocess가 옵션에 따라 고름

모든 함수는 numpy 배열(RGB 또는 흑백)을 받아 numpy 배열을 돌려줌.
"""
import cv2
import numpy as np
from PIL import Image

BINARIZE_NONE = "none"
BINARIZE_FIXED = "fixed"        # 고정 임계값: 밝기가 threshold보다 크면 흰색
BINARIZE_OTSU = "otsu"          # 자동 임계값(Otsu): 이미지 전체 밝기 분포로 임계값을 정함
BINARIZE_ADAPTIVE = "adaptive"  # 적응형: 주변 영역마다 임계값을 따로 정함 (배경 밝기가 고르지 않을 때)
BINARIZE_METHODS = [BINARIZE_NONE, BINARIZE_FIXED, BINARIZE_OTSU, BINARIZE_ADAPTIVE]


def to_array(img: Image.Image | np.ndarray) -> np.ndarray:
    return np.array(img) if isinstance(img, Image.Image) else img


def is_gray(arr: np.ndarray) -> bool:
    return arr.ndim == 2


def upscale(img: Image.Image | np.ndarray, scale: float = 1) -> np.ndarray:
    """확대. 작은 글씨일수록 효과가 큼"""
    arr = to_array(img)
    if scale == 1:
        return arr
    return cv2.resize(arr, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)


def parse_hex_color(color: str) -> tuple[int, int, int]:
    """'#ff8800' → (255, 136, 0)"""
    text = color.strip().lstrip("#")
    if len(text) != 6 or any(ch not in "0123456789abcdefABCDEF" for ch in text):
        raise ValueError(f"색은 #RRGGBB 형식이어야 합니다: {color}")
    return int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16)


def extract_color(arr: np.ndarray, color: tuple[int, int, int], tolerance: int = 30) -> np.ndarray:
    """지정한 색(글자 색)인 픽셀만 검정, 나머지는 전부 흰색인 흑백 이미지 (OCR이 잘 읽는 흰 배경 + 검정 글자)

    R, G, B 각각의 차이가 tolerance 이하면 같은 색으로 봄 (0이면 정확히 같은 색만).
    캡처 화면은 글자 가장자리가 배경과 섞여(안티에일리어싱) 색이 조금씩 달라서 약간의 허용 오차가 필요함.
    """
    rgb = cv2.cvtColor(arr, cv2.COLOR_GRAY2RGB) if is_gray(arr) else arr
    diff = np.abs(rgb.astype(np.int16) - np.array(color, dtype=np.int16)).max(axis=2)
    return np.where(diff <= tolerance, 0, 255).astype(np.uint8)


def to_grayscale(arr: np.ndarray) -> np.ndarray:
    """흑백(회색조) 변환. 색 정보를 버리고 밝기만 남김"""
    return arr if is_gray(arr) else cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)


def invert(arr: np.ndarray) -> np.ndarray:
    """색 반전. 어두운 배경의 밝은 글자를 밝은 배경의 어두운 글자로 바꿀 때 사용"""
    return cv2.bitwise_not(arr)


def denoise(arr: np.ndarray, ksize: int = 3) -> np.ndarray:
    """노이즈 제거(가우시안 블러). ksize는 홀수, 클수록 더 흐려짐"""
    ksize = max(1, int(ksize) | 1)
    return arr if ksize == 1 else cv2.GaussianBlur(arr, (ksize, ksize), 0)


def binarize_fixed(arr: np.ndarray, threshold: int = 150) -> np.ndarray:
    _, out = cv2.threshold(to_grayscale(arr), threshold, 255, cv2.THRESH_BINARY)
    return out


def binarize_otsu(arr: np.ndarray) -> np.ndarray:
    _, out = cv2.threshold(to_grayscale(arr), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return out


def binarize_adaptive(arr: np.ndarray, block_size: int = 11, c: float = 3) -> np.ndarray:
    block_size = max(3, int(block_size) | 1)  # 3 이상의 홀수여야 함
    return cv2.adaptiveThreshold(to_grayscale(arr), 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY,
                                 block_size, c)


def text_bbox(arr: np.ndarray, pad_x: int = 15, pad_y: int = 15) -> tuple[int, int, int, int]:
    """글자가 있는 영역의 (min_x, min_y, max_x, max_y)에 가로 pad_x, 세로 pad_y만큼 여백을 더한 값. 찾지 못하면 이미지 전체

    글자가 밝든 어둡든 상관없도록, 이진화한 뒤 더 적은 쪽 색(대부분의 화면에서 배경보다 글자가 적음)을 글자로 봄.
    """
    binary = arr if is_gray(arr) and set(np.unique(arr)) <= {0, 255} else binarize_otsu(arr)
    height, width = binary.shape[:2]
    text_value = 0 if np.count_nonzero(binary == 0) < binary.size / 2 else 255
    points = np.argwhere(binary == text_value)
    if points.size == 0:
        return 0, 0, width, height
    min_y, min_x = points.min(axis=0)
    max_y, max_x = points.max(axis=0)
    return (max(int(min_x) - pad_x, 0), max(int(min_y) - pad_y, 0),
            min(int(max_x) + pad_x, width), min(int(max_y) + pad_y, height))


def crop_to_text(arr: np.ndarray, pad_x: int = 15, pad_y: int = 15) -> np.ndarray:
    """글자 영역만 잘라내기"""
    min_x, min_y, max_x, max_y = text_bbox(arr, pad_x, pad_y)
    return arr[min_y:max_y, min_x:max_x]
