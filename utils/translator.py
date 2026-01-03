import json
import os

BASE_DIR = os.path.dirname(os.path.dirname(__file__))
I18N_DIR = os.path.join(BASE_DIR, "i18n")


class Translator:
    def __init__(self, lang="en"):
        self.lang = lang
        self.translations = self.load_language(lang)

    def load_language(self, lang):
        path = os.path.join(I18N_DIR, f"{lang}.json")
        if not os.path.exists(path):
            path = os.path.join(I18N_DIR, "en.json")  # fallback
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def t(self, key):
        return self.translations.get(key, key)

    def tr(self):
        return self.translations
