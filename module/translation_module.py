from deep_translator import GoogleTranslator

def translate(text: str) -> str:
    return GoogleTranslator(source='ja', target='ko').translate(text)