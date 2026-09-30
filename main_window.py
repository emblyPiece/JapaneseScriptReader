from PIL import Image
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QWidget, QLabel, QVBoxLayout, QPushButton, QSlider, QHBoxLayout, QSizePolicy

from data_manager import DataManager
from module import image_preprocesser, ocr_module, yomikata_module, image_converter


def set_slider_widget(layout: QHBoxLayout | QVBoxLayout, name:str, min_range:int, max_range:int, step: int, default_value: int):
    text = QLabel(name)
    layout.addWidget(text)
    slider = QSlider(Qt.Orientation.Horizontal)
    slider.setRange(min_range, max_range)
    slider.setSingleStep(step)
    slider.setValue(default_value)
    layout.addWidget(slider)
    return text, slider

class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.cnt = 30
        self.data_manager = DataManager()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_loop)
        self.timer.start(16)
        # 1. 창 제목 및 기본 크기 설정
        self.setWindowTitle("Script Reader v2")
        self.resize(400, 200)

        # 2. 레이아웃 생성 (위젯들을 세로로 배치)
        layout = QVBoxLayout()

        # 3. 위젯(텍스트 라벨, 버튼) 추가
        self.image_label = QLabel("번역 영역을 선택해 주세요.", self)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setStyleSheet("font-size: 18px; font-weight: bold; margin-bottom: 10px;")
        # self.image_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        # self.image_label.setMinimumSize(1, 1)
        layout.addWidget(self.image_label)

        self.text_label = QLabel("인식된 텍스트는 이곳에 표시됩니다.")
        self.text_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text_label.setStyleSheet("font-size: 20px; padding: 8px;")
        self.text_label.setWordWrap(True)
        self.text_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self.text_label)

        # control layout
        control_layout = QHBoxLayout()
        self.slider_text_scale, self.slider_scale = set_slider_widget(control_layout, "Scale", 1, 4, 1, 2)
        self.slider_text_blur, self.slider_blur = set_slider_widget(control_layout, "Blur", 1, 21, 2, 9)
        self.slider_text_block, self.slider_block = set_slider_widget(control_layout, "Block Size", 3, 101, 2, 7)
        self.slider_text_c, self.slider_c = set_slider_widget(control_layout, "C", 1, 30, 1, 4)

        self.button = QPushButton("클릭하여 영역 선택", self)
        self.button.setStyleSheet("font-size: 22px; padding: 8px;")
        self.button.clicked.connect(self.on_button_click)
        layout.addWidget(self.button)

        layout.addLayout(control_layout)
        self.setLayout(layout)

    def on_button_click(self):
        self.data_manager.set_region()

    def update_loop(self):
        scale = self.slider_scale.value()
        blur = self.slider_blur.value()
        block_size = self.slider_block.value()
        c = self.slider_c.value()
        self.slider_text_scale.setText(f"Scale: {scale}")
        self.slider_text_blur.setText(f"Blur: {blur}")
        self.slider_text_block.setText(f"Block Size: {block_size}")
        self.slider_text_c.setText(f"C: {c}")
        if self.data_manager.capture_module is None:
            self.image_label.setText("번역 영역을 선택해 주세요.")
            self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.image_label.setStyleSheet("font-size: 18px; font-weight: bold; margin-bottom: 10px;")
        else :
            pil_image = self.data_manager.capture_module.capture()
            if self.cnt == 60:
                self.cnt = 0
                self.capture(pil_image, scale, blur, block_size, c)
            self.cnt += 1
    def capture(self, pil_img: Image.Image, scale: float | int, blur: int, block_size:int, c: float | int):
        upscaled = image_preprocesser.upscale(pil_img, scale)

        preprocessed = image_preprocesser.preprocess_adaptive(upscaled, 1, int(blur), int(block_size), float(c))
        min_x, min_y, max_x, max_y = image_preprocesser.get_crop_coords(preprocessed)

        # cropped_p = image_preprocesser.get_cropped_image(preprocessed, min_x, min_y, max_x, max_y)
        cropped_img = image_preprocesser.get_cropped_image(upscaled, min_x, min_y, max_x, max_y)

        label_pixmap = image_converter.pil_to_qpixmap(cropped_img)
        label_pixmap = label_pixmap.scaled(self.image_label.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self.image_label.setPixmap(label_pixmap)

        text = ocr_module.get_text(cropped_img)
        text = yomikata_module.convert_sentence(text)
        self.text_label.setText(text)