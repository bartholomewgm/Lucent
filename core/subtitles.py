"""
Субтитры из файлов: SRT, ASS/SSA, WebVTT.

Qt сам умеет только дорожки, встроенные в видео, — внешние файлы разбираем здесь.
Текст реплик переводится в «стилизованный текст» Qt Quick (Text.StyledText):
курсив, жирный, подчёркнутый и цвет остаются, остальная разметка убирается.
"""

import bisect
import codecs
import html
import re
from pathlib import Path

SUBTITLE_EXTENSIONS = (".srt", ".ass", ".ssa", ".vtt")
# Папки рядом с видео, где тоже ищем субтитры — как VLC
SUBTITLE_FOLDERS = {"sub", "subs", "subtitle", "subtitles", "субтитры"}
MAX_FILE_BYTES = 20 * 1024 * 1024  # файл субтитров больше — явно не субтитры

# Язык по имени файла: «Фильм.ru.srt», «Фильм.eng.srt», «Фильм.Russian.srt»
LANGUAGE_WORDS = {
    "ru": "ru", "rus": "ru", "russian": "ru", "рус": "ru", "русский": "ru",
    "uk": "uk", "ua": "uk", "ukr": "uk", "ukrainian": "uk", "укр": "uk",
    "en": "en", "eng": "en", "english": "en", "англ": "en",
    "de": "de", "ger": "de", "deu": "de", "german": "de",
    "fr": "fr", "fre": "fr", "fra": "fr", "french": "fr",
    "es": "es", "spa": "es", "spanish": "es",
    "it": "it", "ita": "it", "italian": "it",
    "pl": "pl", "pol": "pl", "polish": "pl",
    "ja": "ja", "jpn": "ja", "japanese": "ja",
}


def is_subtitle(path) -> bool:
    return Path(path).suffix.lower() in SUBTITLE_EXTENSIONS


# ---------------------------------------------------------------- кодировка

def read_text(path) -> str:
    """Прочитать файл субтитров в любой из обычных кодировок.
    Русские .srt часто в Windows-1251: без угадывания вместо букв были бы «кракозябры»."""
    raw = Path(path).read_bytes()[:MAX_FILE_BYTES]
    for bom, encoding in ((codecs.BOM_UTF8, "utf-8-sig"), (codecs.BOM_UTF16_LE, "utf-16"),
                          (codecs.BOM_UTF16_BE, "utf-16")):
        if raw.startswith(bom):
            return raw.decode(encoding, errors="replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    # Не UTF-8: кириллица (1251) или западноевропейская (1252). В кириллическом
    # тексте байтов выше 0xC0 много — это буквы; в западном они редки (é, ü…)
    letters = sum(1 for b in raw if b >= 0xC0 or 0x41 <= b <= 0x7A)
    high = sum(1 for b in raw if b >= 0xC0)
    encoding = "cp1251" if letters and high / letters > 0.3 else "cp1252"
    return raw.decode(encoding, errors="replace")


# ---------------------------------------------------------------- разметка

# Тег — только «<буква…>» или отметка времени VTT «<00:01.000>»; «<3» остаётся текстом
_TOKEN = re.compile(r"\{[^}]*\}|</?[a-zA-Z][^<>]*>|<\d[\d:.]*>|\\[Nnh]|\n")
_HTML_TAG = re.compile(r"<\s*(/?)\s*([a-zA-Z]+)([^>]*)>")
_COLOR = re.compile(r"""color\s*=\s*["']?(#[0-9a-fA-F]{3,8}|[a-zA-Z]+)""")
_ASS_FLAG = re.compile(r"\\([biu])(\d+)")
_ASS_COLOR = re.compile(r"\\1?c&H([0-9a-fA-F]{1,8})&?")


def to_styled_text(text: str) -> str:
    """Разметка SRT/VTT (<i>, <font color>) и ASS ({\\i1}, \\N) → стилизованный текст Qt.
    Лишние теги (позиция, эффекты, голоса VTT) убираются, сам текст экранируется."""
    out, open_tags = [], []

    def open_tag(tag, attrs=""):
        out.append(f"<{tag}{attrs}>")
        open_tags.append(tag)

    def close_tag(tag):
        if tag in open_tags:
            # закрываем вложенные до нужного — Qt не любит перепутанные теги
            while open_tags:
                last = open_tags.pop()
                out.append(f"</{last}>")
                if last == tag:
                    break

    pos = 0
    for match in _TOKEN.finditer(text):
        out.append(html.escape(text[pos:match.start()], quote=False))
        pos = match.end()
        token = match.group()
        if token in ("\\N", "\\n", "\n"):
            out.append("<br>")
        elif token == "\\h":
            out.append("&nbsp;")
        elif token.startswith("{"):
            # Блок команд ASS: курсив, жирный, подчёркивание, цвет; остальное — мимо
            for flag, value in _ASS_FLAG.findall(token):
                if value != "0":
                    if flag not in open_tags:
                        open_tag(flag)
                else:
                    close_tag(flag)
            color = _ASS_COLOR.search(token)
            if color:
                bgr = color.group(1).rjust(6, "0")[-6:]  # ASS: &HBBGGRR&
                close_tag("font")
                open_tag("font", f' color="#{bgr[4:6]}{bgr[2:4]}{bgr[0:2]}"')
        else:
            tag = _HTML_TAG.match(token)
            if not tag:
                continue  # «<» без тега — например, отметки времени VTT
            closing, name, attrs = tag.group(1), tag.group(2).lower(), tag.group(3)
            if name not in ("i", "b", "u", "font"):
                continue
            if closing:
                close_tag(name)
            elif name == "font":
                color = _COLOR.search(attrs)
                if color:
                    open_tag("font", f' color="{color.group(1)}"')
            else:
                open_tag(name)
    out.append(html.escape(text[pos:], quote=False))
    while open_tags:
        out.append(f"</{open_tags.pop()}>")
    result = "".join(out)
    # Пустые строки по краям реплики не нужны
    result = re.sub(r"^(?:<br>)+|(?:<br>)+$", "", result)
    return result


# ---------------------------------------------------------------- разбор

_TIME = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{1,2})[,.](\d{1,3})")


def _ms(match) -> int:
    hours, minutes, seconds, fraction = match.groups()
    return (((int(hours or 0) * 60 + int(minutes)) * 60 + int(seconds)) * 1000
            + int(fraction.ljust(3, "0")[:3]))


def _parse_timed_blocks(text: str):
    """SRT и VTT: блоки через пустую строку, в блоке строка «начало --> конец», ниже текст"""
    cues = []
    for block in re.split(r"\n[ \t]*\n", text):
        lines = block.strip("\n").split("\n")
        for i, line in enumerate(lines):
            if "-->" not in line:
                continue
            start_text, _, end_text = line.partition("-->")
            start, end = _TIME.search(start_text), _TIME.search(end_text)
            if start and end:
                body = "\n".join(lines[i + 1:]).strip()
                if body:
                    cues.append((_ms(start), _ms(end), body))
            break
    return cues


def _parse_ass(text: str):
    cues, fields, in_events = [], None, False
    for line in text.split("\n"):
        line = line.strip()
        if line.startswith("["):
            in_events = line.lower() == "[events]"
            continue
        if not in_events:
            continue
        key, _, value = line.partition(":")
        key = key.strip().lower()
        if key == "format":
            fields = [f.strip().lower() for f in value.split(",")]
        elif key == "dialogue" and fields:
            parts = value.split(",", len(fields) - 1)
            if len(parts) < len(fields):
                continue
            row = dict(zip(fields, (p.strip() for p in parts)))
            body = parts[fields.index("text")] if "text" in fields else ""
            if re.search(r"\\p[1-9]", body):
                continue  # векторный рисунок, а не текст
            start, end = _TIME.search(row.get("start", "")), _TIME.search(row.get("end", ""))
            if start and end and body.strip():
                cues.append((_ms(start), _ms(end), body.strip()))
    return cues


class SubtitleFile:
    """Реплики одного файла субтитров; text_at(мс) — что показывать в этот момент"""

    def __init__(self, path):
        self.path = Path(path)
        text = read_text(self.path).replace("\r\n", "\n").replace("\r", "\n")
        suffix = self.path.suffix.lower()
        if suffix in (".ass", ".ssa"):
            raw = _parse_ass(text)
        else:
            raw = _parse_timed_blocks(text)
        raw = [(s, e, to_styled_text(body)) for s, e, body in raw if e > s]
        raw = [cue for cue in raw if cue[2]]
        raw.sort(key=lambda cue: cue[0])
        if not raw:
            raise ValueError("в файле нет реплик")
        self.cues = raw
        self._starts = [cue[0] for cue in raw]
        # Самая длинная реплика: дальше назад искать перекрывающиеся бессмысленно
        self._longest = max(end - start for start, end, _ in raw)

    def text_at(self, ms: int) -> str:
        i = bisect.bisect_right(self._starts, ms)
        lines = []
        j = i - 1
        while j >= 0 and ms - self.cues[j][0] <= self._longest:
            start, end, text = self.cues[j]
            if start <= ms < end:
                lines.append(text)
            j -= 1
        return "<br>".join(reversed(lines))


# ---------------------------------------------------------------- поиск рядом с видео

def language_of(path) -> str:
    """Код языка по имени файла («Фильм.ru.srt» → ru); пусто — не понятно"""
    for word in re.split(r"[.\s_\-\[\]()]+", Path(path).stem.lower()):
        if word in LANGUAGE_WORDS:
            return LANGUAGE_WORDS[word]
    return ""


def find_sidecar_subtitles(video_path) -> list:
    """Файлы субтитров к видео: в той же папке и в папках Subs/Subtitles рядом.
    Подходят «Фильм.srt», «Фильм.ru.srt», «Фильм_eng.srt» — имя начинается с имени видео."""
    video = Path(video_path)
    stem = video.stem.lower()
    folders = [video.parent]
    try:
        folders += [d for d in video.parent.iterdir() if d.is_dir() and d.name.lower() in SUBTITLE_FOLDERS]
    except OSError:
        pass
    found = []
    for folder in folders:
        try:
            entries = list(folder.iterdir())
        except OSError:
            continue
        for entry in entries:
            if not is_subtitle(entry) or not entry.is_file():
                continue
            name = entry.stem.lower()
            if name == stem or (name.startswith(stem) and name[len(stem)] in " ._-[("):
                found.append(entry)
    # Сначала лежащие рядом с видео, среди них — точное совпадение имени, потом по алфавиту
    found.sort(key=lambda p: (p.parent != video.parent, p.stem.lower() != stem, p.name.lower()))
    return found
