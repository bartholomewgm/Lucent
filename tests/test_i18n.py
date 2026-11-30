"""Каждая надпись интерфейса переведена на английский и украинский (CLAUDE.md)"""

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.i18n import EN, UK  # noqa: E402

# Вызовы, чьи строковые аргументы — ключи перевода
TRANSLATED_CALLS = {"tr", "bind", "_row", "_stacked_row", "_section", "_pill", "_folder_row"}
NOT_TEXT = {"setText", "setToolTip"}  # второй аргумент bind — имя метода


def strings_to_translate():
    found = {}
    for path in list((ROOT / "ui").glob("*.py")) + list((ROOT / "core").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
            if name in TRANSLATED_CALLS:
                for arg in node.args:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value not in NOT_TEXT:
                        found.setdefault(arg.value, f"{path.name}:{node.lineno}")
            if name == "_segmented":  # варианты: [("Подпись", значение), …]
                for arg in node.args:
                    for item in ast.walk(arg):
                        if (isinstance(item, ast.Tuple) and item.elts and isinstance(item.elts[0], ast.Constant)
                                and isinstance(item.elts[0].value, str)):
                            found.setdefault(item.elts[0].value, f"{path.name}:{node.lineno}")
    # Только русские надписи: «Lucent {}», «1.0x», имена языков переводить не нужно
    return {text: where for text, where in found.items()
            if any("а" <= ch.lower() <= "я" or ch in "ёЁ" for ch in text)}


def main():
    texts = strings_to_translate()
    missing = [(text, where, lang) for text, where in sorted(texts.items())
               for lang, table in (("EN", EN), ("UK", UK)) if text not in table]
    print(f"\n##### Переводы: надписей {len(texts)}")
    for text, where, lang in missing:
        print(f"FAIL нет в {lang}: {text!r}  ({where})")
    print(f"\nИТОГ «Переводы»: {len(texts) * 2 - len(missing)} из {len(texts) * 2}, исключений: 0")
    sys.exit(1 if missing else 0)


if __name__ == "__main__":
    main()
