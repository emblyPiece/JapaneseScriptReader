import re
from dataclasses import dataclass

from sudachipy import dictionary, tokenizer

# SudachiPy: 문맥(형태소 분석) 기반으로 읽기를 결정하므로 pykakasi보다 정확함
# 예) 今日は → pykakasi: こんにちは / Sudachi: 今日[きょう] + は
_tokenizer = dictionary.Dictionary(dict="core").create()
_SPLIT_MODE = tokenizer.Tokenizer.SplitMode.C  # C: 가장 긴 단위 (生真面目, 日本語 등을 한 단어로)

KANJI_PATTERN = re.compile(r'[一-鿿㐀-䶿々〆ヶ]')


@dataclass
class Word:
    surface: str     # 문장에 나온 그대로 (예: 行き)
    reading: str     # 히라가나 읽기 (예: いき)
    lemma: str       # 사전형 (예: 行く) - 사전 검색에 사용
    has_kanji: bool


def kata_to_hira(text: str) -> str:
    return ''.join(chr(ord(ch) - 0x60) if 'ァ' <= ch <= 'ヶ' else ch for ch in text)


def contains_kanji(text: str) -> bool:
    """문자열 내에 한자가 하나라도 포함되어 있는지 검사"""
    return bool(KANJI_PATTERN.search(text))


def is_all_kanji(text: str) -> bool:
    """문자열 전체가 한자로만 이루어져 있는지 검사"""
    return bool(re.fullmatch(r'[一-鿿㐀-䶿々〆ヶ]+', text))


def analyze(sentence: str) -> list[Word]:
    """문장을 단어 단위로 나누고 각 단어의 히라가나 읽기와 사전형을 반환 (줄바꿈은 surface="\\n"인 Word)"""
    words = []
    for line in sentence.splitlines():
        if not line.strip():
            continue
        for m in _tokenizer.tokenize(line, _SPLIT_MODE):
            surface = m.surface()
            if not surface.strip():
                continue
            words.append(Word(
                surface=surface,
                reading=kata_to_hira(m.reading_form()),
                lemma=m.dictionary_form(),
                has_kanji=contains_kanji(surface),
            ))
        words.append(Word("\n", "", "", False))
    return words


def kanji_words(sentence: str) -> list[Word]:
    """한자가 포함된 단어만 (중복 제거, 등장 순서 유지)"""
    seen = set()
    result = []
    for w in analyze(sentence):
        if w.has_kanji and (w.surface, w.reading) not in seen:
            seen.add((w.surface, w.reading))
            result.append(w)
    return result


def convert_sentence(sentence: str) -> str:
    """기존 출력 형식 유지: 한자 단어[읽기] 한 줄씩"""
    return ''.join(f"{w.surface}[{w.reading}]\n" for w in kanji_words(sentence))
