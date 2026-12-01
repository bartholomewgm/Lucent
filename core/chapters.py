"""
Главы видео (chapters): Qt их не читает, поэтому разбираем файл сами.

MKV — элемент Chapters формата Matroska (EBML): ищем его среди элементов Segment,
а если он после видео — по оглавлению SeekHead. MP4 — блок «chpl» (главы Nero,
их пишут многие программы, включая ffmpeg). Нужны только начало и название главы:
по ним находим вступление (кнопка «Пропустить вступление») и титры в конце.
"""

import re
import struct
from pathlib import Path

INTRO = re.compile(r"\b(intro|opening|op|recap|previously|заставка|вступление|опенинг|начальные титры|"
                   r"пролог|ранее)\b", re.I)
CREDITS = re.compile(r"\b(credits|ending|ed|outro|end credits|титры|конечные титры|эндинг)\b", re.I)

# Идентификаторы элементов Matroska
SEGMENT, SEEKHEAD, SEEK, SEEK_ID, SEEK_POSITION = 0x18538067, 0x114D9B74, 0x4DBB, 0x53AB, 0x53AC
CHAPTERS, EDITION, ATOM = 0x1043A770, 0x45B9, 0xB6
TIME_START, DISPLAY, STRING, CLUSTER = 0x91, 0x80, 0x85, 0x1F43B675
UNKNOWN_SIZE = -1


class Chapter:
    def __init__(self, start_ms: int, title: str):
        self.start_ms = start_ms
        self.title = title
        self.end_ms = None  # начало следующей (у последней — конец видео)

    def __repr__(self):
        return f"Chapter({self.start_ms}, {self.title!r}, end={self.end_ms})"


# ---------------------------------------------------------------- MKV

def _vint(data: bytes, pos: int, keep_marker: bool):
    """Число переменной длины EBML: (значение, новая позиция)"""
    first = data[pos]
    length = 1
    while length <= 8 and not first & (0x80 >> (length - 1)):
        length += 1
    if length > 8 or pos + length > len(data):
        raise ValueError("битый EBML")
    value = first if keep_marker else first & (0xFF >> length)
    for b in data[pos + 1:pos + length]:
        value = (value << 8) | b
    if not keep_marker and value == (1 << (7 * length)) - 1:
        value = UNKNOWN_SIZE
    return value, pos + length


def _elements(data: bytes, start: int = 0, end: int = None):
    """Элементы подряд: (id, начало данных, размер)"""
    end = len(data) if end is None else end
    pos = start
    while pos < end:
        element_id, pos = _vint(data, pos, keep_marker=True)
        size, pos = _vint(data, pos, keep_marker=False)
        yield element_id, pos, size
        if size == UNKNOWN_SIZE:
            return
        pos += size


def _uint(data: bytes) -> int:
    return int.from_bytes(data, "big") if data else 0


def _parse_chapters_element(data: bytes) -> list:
    chapters = []
    for eid, pos, size in _elements(data):
        if eid != EDITION:
            continue
        for aid, apos, asize in _elements(data, pos, pos + size):
            if aid != ATOM:
                continue
            start, title = None, ""
            for cid, cpos, csize in _elements(data, apos, apos + asize):
                if cid == TIME_START:
                    start = _uint(data[cpos:cpos + csize]) // 1_000_000  # нс → мс
                elif cid == DISPLAY and not title:
                    for did, dpos, dsize in _elements(data, cpos, cpos + csize):
                        if did == STRING:
                            title = data[dpos:dpos + dsize].decode("utf-8", "replace").strip("\x00 ")
            if start is not None:
                chapters.append(Chapter(start, title))
        if chapters:
            break  # первая редакция глав (обычно она одна)
    return chapters


def _read_mkv(path: Path) -> list:
    with path.open("rb") as f:
        head = f.read(1 << 20)  # заголовок и начало Segment: главы обычно здесь
        pos = 0
        for eid, data_pos, size in _elements(head):
            if eid == SEGMENT:
                pos = data_pos
                break
        else:
            return []
        segment_start = pos
        chapters_at = None
        for eid, data_pos, size in _elements(head, pos):
            if size != UNKNOWN_SIZE and data_pos + size > len(head) and eid != CHAPTERS:
                break  # дальше начала файла — дальше не читаем подряд
            if eid == CHAPTERS:
                f.seek(data_pos)
                return _parse_chapters_element(f.read(min(size, 4 << 20)))
            if eid == SEEKHEAD:
                for sid, spos, ssize in _elements(head, data_pos, data_pos + size):
                    if sid != SEEK:
                        continue
                    target, offset = None, None
                    for kid, kpos, ksize in _elements(head, spos, spos + ssize):
                        if kid == SEEK_ID:
                            target = _uint(head[kpos:kpos + ksize])
                        elif kid == SEEK_POSITION:
                            offset = _uint(head[kpos:kpos + ksize])
                    if target == CHAPTERS and offset is not None:
                        chapters_at = segment_start + offset
            if eid == CLUSTER:
                break
        if chapters_at is None:
            return []
        f.seek(chapters_at)
        block = f.read(16)
        eid, pos = _vint(block, 0, keep_marker=True)
        size, pos = _vint(block, pos, keep_marker=False)
        if eid != CHAPTERS or size == UNKNOWN_SIZE:
            return []
        f.seek(chapters_at + pos)
        return _parse_chapters_element(f.read(min(size, 4 << 20)))


# ---------------------------------------------------------------- MP4

def _atoms(f, start: int, end: int):
    pos = start
    while pos + 8 <= end:
        f.seek(pos)
        header = f.read(8)
        if len(header) < 8:
            return
        size, kind = struct.unpack(">I4s", header)
        offset = 8
        if size == 1:
            size = struct.unpack(">Q", f.read(8))[0]
            offset = 16
        elif size == 0:
            size = end - pos
        if size < offset:
            return
        yield kind, pos + offset, pos + size
        pos += size


def _read_mp4(path: Path) -> list:
    with path.open("rb") as f:
        f.seek(0, 2)
        file_end = f.tell()
        for kind, start, end in _atoms(f, 0, file_end):
            if kind != b"moov":
                continue
            for kind2, start2, end2 in _atoms(f, start, end):
                if kind2 != b"udta":
                    continue
                for kind3, start3, end3 in _atoms(f, start2, end2):
                    if kind3 == b"chpl":
                        f.seek(start3)
                        return _parse_chpl(f.read(min(end3 - start3, 1 << 20)))
    return []


def _parse_chpl(data: bytes) -> list:
    """Главы Nero: версия (1 байт), флаги (3), у версии 1 ещё 4 зарезервированных,
    количество, записи «время в единицах по 100 нс (8 байт), длина названия, название»"""
    pos = 8 if data[0] == 1 else 4
    if pos >= len(data):
        return []
    count = data[pos]
    pos += 1
    chapters = []
    for _ in range(count):
        if pos + 9 > len(data):
            break
        start = struct.unpack(">Q", data[pos:pos + 8])[0] // 10_000  # 100 нс → мс
        length = data[pos + 8]
        title = data[pos + 9:pos + 9 + length].decode("utf-8", "replace")
        chapters.append(Chapter(start, title))
        pos += 9 + length
    return chapters


# ---------------------------------------------------------------- общее

def read_chapters(path, duration_ms: int = 0) -> list:
    """Главы файла по порядку; не получилось прочитать или их нет — []"""
    path = Path(path)
    try:
        suffix = path.suffix.lower()
        if suffix in (".mkv", ".mka", ".webm"):
            chapters = _read_mkv(path)
        elif suffix in (".mp4", ".m4v", ".mov"):
            chapters = _read_mp4(path)
        else:
            return []
    except (OSError, ValueError, struct.error, IndexError):
        return []
    chapters.sort(key=lambda c: c.start_ms)
    for current, following in zip(chapters, chapters[1:] + [None]):
        current.end_ms = following.start_ms if following else (duration_ms or None)
    return chapters


def is_intro(chapter) -> bool:
    return bool(INTRO.search(chapter.title or ""))


def intro_skip_target(chapters: list, position_ms: int):
    """Сейчас вступление — куда перейти по «Пропустить вступление» (мс); иначе None.
    Несколько глав-вступлений подряд («Ранее» → «Заставка») пропускаются разом"""
    for i, chapter in enumerate(chapters):
        if chapter.end_ms and chapter.start_ms <= position_ms < chapter.end_ms and is_intro(chapter):
            end = chapter.end_ms
            for following in chapters[i + 1:]:
                if not is_intro(following) or not following.end_ms:
                    break
                end = following.end_ms
            return end
    return None


def credits_start(chapters: list):
    """Начало титров в конце (последняя глава «Титры»/«Ending»); нет — None"""
    if len(chapters) >= 2 and CREDITS.search(chapters[-1].title or ""):
        return chapters[-1].start_ms
    return None
