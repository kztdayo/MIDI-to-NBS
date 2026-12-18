import json
import os

LANGS = {"ja": "日本語", "en": "English"}
APP_DIR_NAME = "Midi2Nbs"
CONFIG_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP_DIR_NAME)
CONFIG_PATH = os.path.join(CONFIG_DIR, "config.json")


def _system_lang() -> str:
    try:
        import ctypes
        primary = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
        return "ja" if primary == 0x11 else "en"
    except (ImportError, AttributeError, OSError):
        return "ja"  # Windows 以外では日本語を既定にする


def load_lang() -> str:
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            lang = json.load(f).get("lang")
        if lang in LANGS:
            return lang
    except (OSError, ValueError, AttributeError):
        pass  # 設定ファイルが無い・壊れている場合はOSの言語に従う
    return _system_lang()


def save_lang(lang: str):
    try:
        os.makedirs(CONFIG_DIR, exist_ok=True)
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump({"lang": lang}, f)
    except OSError:
        pass  # 言語設定を保存できなくても、アプリの動作には影響しない


class Translator:

    def __init__(self, table: dict):
        self.table = table
        self.lang = load_lang()

    def __call__(self, key: str, **kw) -> str:
        s = self.table.get(self.lang, {}).get(key)
        if s is None:
            s = self.table["ja"].get(key, key)
        return s.format(**kw) if kw else s

    def set(self, lang: str):
        if lang in LANGS:
            self.lang = lang
            save_lang(lang)


def enable_dpi_awareness():
    # Tk を作る前に呼ぶ。呼ばないと高 DPI の画面で標準部品がぼやける。
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (ImportError, AttributeError, OSError):
        pass  # Windows 以外・古い Windows では OS の拡大表示に任せる


def ui_scale(widget) -> float:
    return widget.winfo_fpixels("1i") / 96.0
