from PyQt6.QtGui import QImage, QPixmap
from PIL import Image

def pil_to_qpixmap(pil_image: Image.Image) -> QPixmap:
    """PIL Image 객체를 PyQt6에서 표시 가능한 QPixmap으로 변환합니다."""
    # RGB 모드로 통일
    if pil_image.mode != "RGB":
        pil_image = pil_image.convert("RGB")

    width, height = pil_image.size
    # PIL 이미지를 raw bytes로 변환
    data = pil_image.tobytes("raw", "RGB")

    # QImage 생성 (데이터, 가로, 세로, 바이트 스파인, 포맷)
    qimage = QImage(data, width, height, width * 3, QImage.Format.Format_RGB888)

    # QPixmap으로 변환하여 반환
    return QPixmap.fromImage(qimage)