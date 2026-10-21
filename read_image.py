"""이미지 파일 하나를 OCR → 한자 읽기까지 처리해서 출력 (GUI 없이 동작 확인용)

사용법: python read_image.py samples/hard_game.png [RapidOCR|Tesseract]
"""
import sys

from module import ocr_module, yomikata_module, dictionary_links

if __name__ == "__main__":
    path = sys.argv[1]
    engine = sys.argv[2] if len(sys.argv) > 2 else ocr_module.ENGINE_RAPID

    text = ocr_module.get_text(path, engine=engine)
    print("[인식 결과]")
    print(text)
    print("\n[한자 읽기]")
    for w in yomikata_module.kanji_words(text):
        print(f"{w.surface}[{w.reading}]  사전형: {w.lemma}  {dictionary_links.get_url(w.lemma)}")
