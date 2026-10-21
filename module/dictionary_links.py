from urllib.parse import quote

# 단어를 클릭했을 때 열 사전 목록 (이름, URL 템플릿)
DICTIONARIES = {
    "네이버": "https://ja.dict.naver.com/#/search?query={}",
    "Jisho": "https://jisho.org/search/{}",
    "Weblio": "https://www.weblio.jp/content/{}",
}


def get_url(word: str, dictionary: str = "네이버") -> str:
    return DICTIONARIES[dictionary].format(quote(word))


def get_all_urls(word: str) -> dict[str, str]:
    return {name: get_url(word, name) for name in DICTIONARIES}
