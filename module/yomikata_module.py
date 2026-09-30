import pykakasi
import re

kks = pykakasi.kakasi()
KANJI_PATTERN = re.compile(r'[\u4e00-\u9faf]')

def convert_sentence(sentence: str) -> str:
    converted = kks.convert(sentence)
    result = ""
    for item in converted:
        if contains_kanji(item['orig']):
            result += f"{item['orig']}[{item['hira']}]\n"
    return result

def contains_kanji(text: str) -> bool:
    """문자열 내에 한자가 하나라도 포함되어 있는지 검사"""
    return bool(KANJI_PATTERN.search(text))

def is_all_kanji(text: str) -> bool:
    """문자열 전체가 한자로만 이루어져 있는지 검사"""
    return bool(re.fullmatch(r'[\u4e00-\u9faf]+', text))