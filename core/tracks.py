"""
Общее для звуковых дорожек и дорожек субтитров: подпись по метаданным Qt
(язык и название дорожки, как их записали в файл).
"""

from PyQt6.QtCore import QLocale
from PyQt6.QtMultimedia import QMediaMetaData

from core.i18n import tr


def track_info(meta, index: int) -> tuple:
    """(подпись, код языка) дорожки: «Русский — Дубляж», «English»; без данных — «Дорожка 2»"""
    language = meta.value(QMediaMetaData.Key.Language)
    title = meta.value(QMediaMetaData.Key.Title) or ""
    code, name = "", ""
    if isinstance(language, QLocale.Language) and language not in (
            QLocale.Language.AnyLanguage, QLocale.Language.C):
        code = QLocale(language).name().split("_")[0]
        # «American English» у Qt — просто English: страна дорожки неизвестна
        name = "English" if code == "en" else QLocale(language).nativeLanguageName()
        name = name[:1].upper() + name[1:]
    if title and title.lower() == name.lower():
        title = ""
    label = " — ".join(part for part in (name, title) if part) or tr("Дорожка {}").format(index + 1)
    return label, code
