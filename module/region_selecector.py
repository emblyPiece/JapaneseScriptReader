from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6.QtCore import Qt, QRect, QPoint, pyqtSignal
from PyQt6.QtGui import QPainter, QPen, QColor

class RegionSelector(QWidget):
    region_selected : pyqtSignal = pyqtSignal(QRect)
    def __init__(self):
        super().__init__()
        # 1. 창 테두리 제거 및 항상 위에 표시
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        # 2. 전체 화면을 덮도록 설정 및 마우스 커서 십자가 모양으로 변경
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.CrossCursor)

        self.start_point = QPoint()
        self.end_point = QPoint()
        self.is_selecting = False
        self.selected_rect = None

    def start_selection(self):
        """선택 모드 가동 (모니터 전체 크기로 창 확대)"""
        self.selected_rect = None
        screen = QApplication.primaryScreen().geometry()
        self.setGeometry(screen)
        self.show()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.start_point = event.pos()
            self.end_point = event.pos()
            self.is_selecting = True
            self.update()  # 화면 다시 그리기

    def mouseMoveEvent(self, event):
        if self.is_selecting:
            self.end_point = event.pos()
            self.update()  # 마우스 이동할 때마다 사각형 갱신

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.is_selecting:
            self.end_point = event.pos()
            self.is_selecting = False

            # 최종 선택된 영역 좌표 계산 (x, y, w, h)
            self.selected_rect = QRect(self.start_point, self.end_point).normalized()

            # 2. 너무 작은 클릭(드래그 오류)이 아닌 경우에만 시그널 발사
            if self.selected_rect.width() > 10 and self.selected_rect.height() > 10:
                # 💥 영역 선택이 완료되었음을 감지하고 좌표(selected_rect) 전달!
                self.region_selected.emit(self.selected_rect)

            self.close()  # 창 닫기
            self.close()  # 영역 선택 완료 후 닫기

    def paintEvent(self, event):
        """화면에 어두운 배경과 선택 영역 테두리를 그리는 함수"""
        painter = QPainter(self)

        # 1. 전체 화면을 약간 어두운 반투명 검은색으로 채움
        painter.fillRect(self.rect(), QColor(0, 0, 0, 100))

        # 2. 드래그 중이라면 선택 영역 표시
        if self.is_selecting or self.selected_rect:
            current_rect = QRect(self.start_point, self.end_point).normalized()

            # 선택 영역 안쪽은 맑게 뚫어짐(투명)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            painter.fillRect(current_rect, Qt.GlobalColor.transparent)

            # 다시 기본 그리기 모드로 복귀하여 테두리 선 그리기
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            pen = QPen(QColor(255, 0, 0), 2, Qt.PenStyle.SolidLine)  # 빨간색 2px 테두리
            painter.setPen(pen)
            painter.drawRect(current_rect)