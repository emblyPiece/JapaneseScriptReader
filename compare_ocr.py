"""설치된 OCR 엔진들을 같은 이미지로 돌려서 결과와 걸린 시간을 비교

사용법: python compare_ocr.py                      (samples 폴더의 이미지 전체)
       python compare_ocr.py 내캡처1.png 내캡처2.png
       python compare_ocr.py --pre [이미지...]      (전처리 없이 / 기본 전처리 적용, 두 가지를 함께 비교)
"""
import glob
import sys
import time

from PIL import Image

from module import ocr_module, pipeline

if __name__ == "__main__":
    args = sys.argv[1:]
    with_pre = "--pre" in args
    paths = [a for a in args if a != "--pre"] or sorted(p for p in glob.glob("samples/*.png") if "screenshot" not in p)

    engines = []
    for engine in (e for e in ocr_module.ENGINES if ocr_module.is_available(e)):
        try:
            ocr_module.get_text(paths[0], engine=engine)  # 모델 로딩 시간은 비교에서 빼기 위해 한 번 미리 실행
            engines.append(engine)
        except Exception as e:
            print(f"[{engine}] 사용 불가: {type(e).__name__}: {e}")
    print("비교할 엔진:", ", ".join(engines))

    modes = [("원본", None)] + ([("전처리", pipeline.DEFAULT_PREPROCESS)] if with_pre else [])
    for path in paths:
        print(f"\n===== {path}")
        original = Image.open(path).convert("RGB")
        for mode, options in modes:
            image = pipeline.preprocess(original, **options) if options else original
            for engine in engines:
                started = time.perf_counter()
                text = ocr_module.get_text(image, engine=engine)
                elapsed = (time.perf_counter() - started) * 1000
                label = f"{engine} / {mode}" if with_pre else engine
                print(f"[{label}] {elapsed:.0f}ms")
                print("  " + (text.replace("\n", "\n  ") or "(인식된 글자 없음)"))
