"""설치된 OCR 엔진들을 같은 이미지로 돌려서 결과와 걸린 시간을 비교

사용법: python compare_ocr.py                 (samples 폴더의 이미지 전체)
       python compare_ocr.py 내캡처1.png 내캡처2.png
"""
import glob
import sys
import time

from module import ocr_module

if __name__ == "__main__":
    paths = sys.argv[1:] or sorted(p for p in glob.glob("samples/*.png") if "screenshot" not in p)
    engines = [e for e in ocr_module.ENGINES if ocr_module.is_available(e)]
    print("비교할 엔진:", ", ".join(engines))

    for engine in engines:
        try:
            ocr_module.get_text(paths[0], engine=engine)  # 모델 로딩 시간은 비교에서 빼기 위해 한 번 미리 실행
        except Exception as e:
            print(f"[{engine}] 사용 불가: {type(e).__name__}: {e}")
            engines.remove(engine)

    for path in paths:
        print(f"\n===== {path}")
        for engine in engines:
            started = time.perf_counter()
            text = ocr_module.get_text(path, engine=engine)
            elapsed = (time.perf_counter() - started) * 1000
            print(f"[{engine}] {elapsed:.0f}ms")
            print("  " + (text.replace("\n", "\n  ") or "(인식된 글자 없음)"))
