import os
import pytesseract
from PIL import Image

tesseract_cmd_path: str | None = "C:/Program Files/Tesseract-OCR/tesseract.exe"
if tesseract_cmd_path and os.path.exists(tesseract_cmd_path):
    pytesseract.pytesseract.tesseract_cmd = tesseract_cmd_path

def get_text(
        image: Image.Image | str,
        is_vertical: bool = False,
        psm: int = 6,
) -> str:
    """PIL Image 객체 또는 이미지 경로를 입력받아 일본어 텍스트를 추출합니다.

    :param image: PIL.Image 객체 또는 이미지 파일 경로 (str)
    :param is_vertical: 세로쓰기 여부 (True: jpn_vert, False: jpn)
    :param psm: Page Segmentation Mode (기본값 6: 단일 균일 텍스트 블록)
                - 3: 자동 분할 (일반 문서)
                - 6: 단일 텍스트 블록 (만화 말풍선, 단문 영역에 적합)
                - 11: 순서 없는 흩어진 텍스트 검색
    :return: 인식된 일본어 텍스트
    """
    # 이미지 파일 경로(str)가 입력된 경우 PIL Image로 로드
    if isinstance(image, str):
        if not os.path.exists(image):
            raise FileNotFoundError(f"이미지 파일을 찾을 수 없습니다: {image}")
        image = Image.open(image)

    # 언어 모델 선택 (세로쓰기 vs 가로쓰기)
    lang = "jpn_vert" if is_vertical else "jpn"

    # Tesseract 설정 옵션
    # --psm: 이미지 레이아웃 분석 모드
    # --oem 3: Default, neural nets LSTM engine만 사용
    config = f"--oem 3 --psm {psm}"

    try:
        text = pytesseract.image_to_string(image, lang=lang, config=config)
        # 불필요한 공백 및 줄바꿈 정리
        return text.strip()
    except pytesseract.TesseractError as e:
        print(
            f"[OCR Error] Tesseract 실행 중 오류가 발생했습니다. 언어 팩(jpn/jpn_vert)이 설치되어 있는지 확인하세요."
        )
        raise e