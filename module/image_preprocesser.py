import cv2
import numpy as np
from PIL import Image

def upscale(img: Image.Image | np.ndarray, scale: float = 1) -> np.ndarray:
    arr: np.ndarray = img
    if isinstance(img, Image.Image):
        arr: np.ndarray = np.array(img)
    arr = cv2.resize(arr, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    return arr

def preprocess_simple(img: Image.Image | np.ndarray, scale: float=1) -> Image.Image:
    arr: np.ndarray = img
    if isinstance(img, Image.Image):
        arr: np.ndarray = np.array(img)
    # 1. PIL Image -> OpenCV(numpy array) 변환

    arr = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    arr = cv2.resize(arr, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

    # 3. 임계값(Threshold)을 기준으로 흑백 이진화 (127 기준)
    # 글자가 어둡고 배경이 밝으면 THRESH_BINARY 사용
    _, arr = cv2.threshold(arr, 150, 255, cv2.THRESH_BINARY)

    # 4. OpenCV -> PIL Image 변환 후 반환

    return Image.fromarray(arr)

def preprocess_adaptive(img: Image.Image | np.ndarray, scale:float=1, blur:int = 1, block_size:int = 11, c:float = 3) -> np.ndarray:
    arr: np.ndarray = img
    if isinstance(img, Image.Image):
        arr: np.ndarray = np.array(img)

    if scale != 1:
        arr = upscale(arr, scale)
    arr = cv2.bitwise_not(arr)
    arr = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
    # 1. 자잘한 노이즈 제거 (가우시안 블러)
    if blur != 1:
        arr = cv2.GaussianBlur(arr, (blur, blur), 0)

    # 2. 적응형 이진화 적용
    arr = cv2.adaptiveThreshold(
        arr,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        block_size,
        c
    )
    return arr

def crop_image(img: Image.Image | np.ndarray, th: int = 10, padding:int = 15) -> np.ndarray:
    arr: np.ndarray = img
    if isinstance(img, Image.Image):
        arr: np.ndarray = np.array(img)

    black_pixels = np.argwhere(arr <= th)
    if black_pixels.size == 0:
        print("no black pixels")
        return arr
    height, width = arr.shape[:2]
    min_x = max(int(black_pixels[:, 1].min()) - padding, 0)
    min_y = max(int(black_pixels[:, 0].min()) - padding, 0)
    max_x = min(int(black_pixels[:, 1].max()) + padding, width)
    max_y = min(int(black_pixels[:, 0].max()) + padding, height)
    cropped_img = arr[min_y:max_y, min_x:max_x]
    return cropped_img

def get_cropped_image(img: Image.Image | np.ndarray, min_x, min_y, max_x, max_y) -> Image.Image:
    arr: np.ndarray = img
    if isinstance(img, Image.Image):
        arr: np.ndarray = np.array(img)
    cropped_arr = arr[min_y:max_y, min_x:max_x]
    return Image.fromarray(cropped_arr)

def get_crop_coords(img: Image.Image | np.ndarray, th: int = 10, padding:int = 15) -> tuple:
    arr: np.ndarray = img
    if isinstance(img, Image.Image):
        arr: np.ndarray = np.array(img)

    black_pixels = np.argwhere(arr <= th)
    height, width = arr.shape[:2]
    if black_pixels.size == 0:
        print("no black pixels")
        return 0, 0, width, height
    min_x = max(int(black_pixels[:, 1].min()) - padding, 0)
    min_y = max(int(black_pixels[:, 0].min()) - padding, 0)
    max_x = min(int(black_pixels[:, 1].max()) + padding, width)
    max_y = min(int(black_pixels[:, 0].max()) + padding, height)
    return min_x, min_y, max_x, max_y

