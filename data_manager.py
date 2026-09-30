from PyQt6.QtCore import QRect
from module.region_selecector import RegionSelector
from module.capture_module import CaptureModule

class DataManager:
    def __init__(self):
        super().__init__()
        self.selector = RegionSelector()
        self.selector.region_selected.connect(self.region_selected)
        self.capture_module: CaptureModule | None = None

    def set_region(self):
        self.selector.start_selection()
    def region_selected(self, rect: QRect):
        self.capture_module = CaptureModule(rect.x(), rect.y(), rect.width(), rect.height())
