import mss
import win32gui
import win32ui
from ctypes import windll
from PIL import Image

class CaptureModule:
    def __init__(self, x, y, width, height):
        super().__init__()
        self.monitor = {
            "top": int(y),
            "left": int(x),
            "width": int(width),
            "height": int(height)
        }
    def capture(self) -> Image.Image:
        with mss.MSS() as sct:
            # 지정된 영역 캡처 (Screen Shot 객체 생성)
            sct_img = sct.grab(self.monitor)

            # Tesseract OCR이나 OpenCV에서 바로 쓸 수 있도록 PIL Image 객체로 변환
            img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
            return img

    def capture_hidden_window(self, window_title: str) -> Image.Image | None:
        # 1. 창 핸들(HWND) 구하기
        hwnd = win32gui.FindWindow(None, window_title)
        if not hwnd:
            # 부분 제목으로 검색
            def callback(h, extra):
                if window_title.lower() in win32gui.GetWindowText(h).lower():
                    extra.append(h)

            hwnds = []
            win32gui.EnumWindows(callback, hwnds)
            if not hwnds:
                print(f"'{window_title}' 창을 찾을 수 없습니다.")
                return None
            hwnd = hwnds[0]

        # 2. 창 크기 계산 (Client 영역 또는 전체 영역)
        left, top, right, bottom = win32gui.GetWindowRect(hwnd)
        width = right - left
        height = bottom - top

        if width <= 0 or height <= 0:
            print("창 크기가 올바르지 않습니다. (최소화 상태일 수 있음)")
            return None

        # 3. DC(Device Context) 생성 및 비트맵 버퍼 생성
        hwnd_dc = win32gui.GetWindowDC(hwnd)
        mfc_dc = win32ui.CreateDCFromHandle(hwnd_dc)
        save_dc = mfc_dc.CreateCompatibleDC()

        save_bitmap = win32ui.CreateBitmap()
        save_bitmap.CreateCompatibleBitmap(mfc_dc, width, height)
        save_dc.SelectObject(save_bitmap)

        # 4. PrintWindow 호출 (PW_RENDERFULLCONTENT = 2 : Windows 8.1+ 전용 그래픽 옵션)
        # PW_RENDERFULLCONTENT 옵션을 주어야 DirectX/OpenGL 등 최신 그래픽 렌더링 창도 깨끗하게 캡처됩니다.
        result = windll.user32.PrintWindow(hwnd, save_dc.GetSafeHdc(),
                                           3)  # 3 = PW_CLIENTONLY(1) | PW_RENDERFULLCONTENT(2)

        # 5. 비트맵 데이터를 PIL Image로 변환
        bmp_info = save_bitmap.GetInfo()
        bmp_str = save_bitmap.GetBitmapBits(True)
        img = Image.frombuffer(
            'RGB',
            (bmp_info['bmWidth'], bmp_info['bmHeight']),
            bmp_str, 'raw', 'BGRX', 0, 1
        )

        # 6. 사용한 C++ 그래픽 리소스 메모리 해제 (필수)
        win32gui.DeleteObject(save_bitmap.GetHandle())
        save_dc.DeleteDC()
        mfc_dc.DeleteDC()
        win32gui.ReleaseDC(hwnd, hwnd_dc)

        if result != 1:
            print("PrintWindow 캡처 실패")
            return None

        return img