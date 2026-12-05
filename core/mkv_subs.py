"""
Встроенные в MKV субтитры ASS/SSA — для libass (core/libass.py).

Qt отдаёт встроенные субтитры только простым текстом, без стилей, положения и шрифтов,
а в аниме-релизах оформленные субтитры почти всегда внутри MKV. Поэтому читаем дорожку
сами (Matroska/EBML): заголовок скрипта (CodecPrivate) + реплики из блоков кластеров,
и собираем из них обычный файл .ass. Шрифты, вложенные в MKV (Attachments), кладём в
папку рядом — AssRenderer подключает её (ass_set_fonts_dir).

Результат кэшируется в %TEMP%\\Lucent-subs (ключ: путь, размер, время изменения, дорожка):
второй раз то же видео открывается сразу. Чтение — в фоновом потоке (MkvAssExtractor):
по кластерам идём через seek, читая только заголовки блоков чужих дорожек.
"""

import hashlib
import re
import tempfile
import threading
import zlib
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal

from core import logs

# Идентификаторы элементов Matroska
EBML, SEGMENT, SEEKHEAD, SEEK, SEEK_ID, SEEK_POSITION = 0x1A45DFA3, 0x18538067, 0x114D9B74, 0x4DBB, 0x53AB, 0x53AC
INFO, TIMESTAMP_SCALE = 0x1549A966, 0x2AD7B1
TRACKS, TRACK_ENTRY, TRACK_NUMBER, TRACK_TYPE = 0x1654AE6B, 0xAE, 0xD7, 0x83
CODEC_ID, CODEC_PRIVATE, LANGUAGE, NAME = 0x86, 0x63A2, 0x22B59C, 0x536E
CONTENT_ENCODINGS, CONTENT_ENCODING, CONTENT_SCOPE = 0x6D80, 0x6240, 0x5032
CONTENT_COMPRESSION, COMP_ALGO, COMP_SETTINGS = 0x5034, 0x4254, 0x4255
ATTACHMENTS, ATTACHED_FILE, FILE_NAME, FILE_MIME, FILE_DATA = 0x1941A469, 0x61A7, 0x466E, 0x4660, 0x465C
CLUSTER, CLUSTER_TIMESTAMP, SIMPLE_BLOCK, BLOCK_GROUP, BLOCK, BLOCK_DURATION = (
    0x1F43B675, 0xE7, 0xA3, 0xA0, 0xA1, 0x9B)
CUES, TAGS, CHAPTERS = 0x1C53BB6B, 0x1254C367, 0x1043A770
TOP_LEVEL = {SEEKHEAD, INFO, TRACKS, ATTACHMENTS, CLUSTER, CUES, TAGS, CHAPTERS}
SUBTITLE_TYPE = 0x11
ASS_CODECS = ("S_TEXT/ASS", "S_TEXT/SSA", "S_ASS", "S_SSA")
FONT_EXT = (".ttf", ".otf", ".ttc", ".otc")
UNKNOWN = -1
CACHE_DIR = Path(tempfile.gettempdir()) / "Lucent-subs"
CACHE_VERSION = 1


class Track:
    def __init__(self, number: int, codec: str, language: str, name: str, private: bytes, encodings: list):
        self.number = number
        self.codec = codec
        self.language = language
        self.name = name
        self.private = private
        self.encodings = encodings  # [(scope, алгоритм, настройки)]: сжатие zlib / отрезанный заголовок

    @property
    def is_ass(self) -> bool:
        return self.codec.upper() in ASS_CODECS

    def __repr__(self):
        return f"Track({self.number}, {self.codec}, {self.language!r}, {self.name!r})"


# ---------------------------------------------------------------- EBML

def _vint(data: bytes, pos: int, keep_marker: bool):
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
        value = UNKNOWN
    return value, pos + length


def _elements(data: bytes, start: int = 0, end: int = None):
    end = len(data) if end is None else end
    pos = start
    while pos < end:
        element_id, pos = _vint(data, pos, True)
        size, pos = _vint(data, pos, False)
        if size == UNKNOWN:
            size = end - pos
        yield element_id, pos, size
        pos += size


def _uint(data: bytes) -> int:
    return int.from_bytes(data, "big") if data else 0


def _header(f, pos: int):
    """Заголовок элемента в файле: (id, начало данных, размер) или None в конце файла"""
    f.seek(pos)
    head = f.read(16)
    if len(head) < 2:
        return None
    element_id, p = _vint(head, 0, True)
    size, p = _vint(head, p, False)
    return element_id, pos + p, size


def _top_level(f) -> tuple:
    """Начало Segment и где лежат его элементы: {id: [смещения заголовков]}"""
    pos = 0
    found = {}
    while True:
        header = _header(f, pos)
        if header is None:
            raise ValueError("не MKV")
        element_id, data_pos, size = header
        if element_id == SEGMENT:
            segment = data_pos
            segment_end = None if size == UNKNOWN else data_pos + size
            break
        if element_id != EBML or size == UNKNOWN:
            raise ValueError("не MKV")
        pos = data_pos + size
    # Подряд — до первого кластера; что после него (вложения, теги) — по оглавлению SeekHead
    pos = segment
    while segment_end is None or pos < segment_end:
        header = _header(f, pos)
        if header is None:
            break
        element_id, data_pos, size = header
        found.setdefault(element_id, []).append(pos)
        if element_id == CLUSTER or size == UNKNOWN:
            break
        if element_id == SEEKHEAD:
            f.seek(data_pos)
            data = f.read(min(size, 1 << 20))
            for sid, spos, ssize in _elements(data):
                if sid != SEEK:
                    continue
                target = offset = None
                for kid, kpos, ksize in _elements(data, spos, spos + ssize):
                    if kid == SEEK_ID:
                        target = _uint(data[kpos:kpos + ksize])
                    elif kid == SEEK_POSITION:
                        offset = _uint(data[kpos:kpos + ksize])
                if target in TOP_LEVEL and offset is not None and segment + offset not in found.get(target, []):
                    found.setdefault(target, []).append(segment + offset)
        pos = data_pos + size
    return segment, found


def _read_element(f, pos: int, expected: int, limit: int = 64 << 20) -> bytes:
    header = _header(f, pos)
    if header is None or header[0] != expected or header[2] == UNKNOWN or header[2] > limit:
        return b""
    f.seek(header[1])
    return f.read(header[2])


def _parse_tracks(data: bytes) -> list:
    tracks = []
    for eid, pos, size in _elements(data):
        if eid != TRACK_ENTRY:
            continue
        fields = {"number": 0, "type": 0, "codec": "", "language": "eng", "name": "", "private": b""}
        encodings = []
        for cid, cpos, csize in _elements(data, pos, pos + size):
            value = data[cpos:cpos + csize]
            if cid == TRACK_NUMBER:
                fields["number"] = _uint(value)
            elif cid == TRACK_TYPE:
                fields["type"] = _uint(value)
            elif cid == CODEC_ID:
                fields["codec"] = value.decode("ascii", "replace").strip("\x00")
            elif cid == CODEC_PRIVATE:
                fields["private"] = value
            elif cid == LANGUAGE:
                fields["language"] = value.decode("ascii", "replace").strip("\x00")
            elif cid == NAME:
                fields["name"] = value.decode("utf-8", "replace").strip("\x00")
            elif cid == CONTENT_ENCODINGS:
                for nid, npos, nsize in _elements(data, cpos, cpos + csize):
                    if nid != CONTENT_ENCODING:
                        continue
                    scope, algo, settings = 1, None, b""
                    for kid, kpos, ksize in _elements(data, npos, npos + nsize):
                        if kid == CONTENT_SCOPE:
                            scope = _uint(data[kpos:kpos + ksize])
                        elif kid == CONTENT_COMPRESSION:
                            algo = 0
                            for zid, zpos, zsize in _elements(data, kpos, kpos + ksize):
                                if zid == COMP_ALGO:
                                    algo = _uint(data[zpos:zpos + zsize])
                                elif zid == COMP_SETTINGS:
                                    settings = data[zpos:zpos + zsize]
                    if algo is not None:
                        encodings.append((scope, algo, settings))
        if fields["type"] == SUBTITLE_TYPE:
            tracks.append(Track(fields["number"], fields["codec"], fields["language"], fields["name"],
                                fields["private"], encodings))
    return tracks


def _decode(data: bytes, encodings: list, scope: int) -> bytes:
    """Снять сжатие: zlib (0) или отрезанный общий заголовок (3)"""
    for enc_scope, algo, settings in reversed(encodings):
        if not enc_scope & scope:
            continue
        if algo == 0:
            data = zlib.decompress(data)
        elif algo == 3:
            data = settings + data
        else:
            raise ValueError(f"сжатие {algo} не поддерживается")
    return data


def subtitle_tracks(path) -> list:
    """Дорожки субтитров MKV по порядку (тот же порядок, что у Qt в subtitleTracks())"""
    try:
        with open(path, "rb") as f:
            _segment, found = _top_level(f)
            if TRACKS not in found:
                return []
            return _parse_tracks(_read_element(f, found[TRACKS][0], TRACKS))
    except (OSError, ValueError, IndexError):
        return []


# ---------------------------------------------------------------- сборка .ass

def _ass_time(ms: int) -> str:
    cs = max(0, int(round(ms / 10)))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _header_text(private: bytes) -> str:
    """Заголовок скрипта из CodecPrivate; в конце — секция [Events] со строкой Format"""
    text = private.decode("utf-8-sig", "replace").replace("\r\n", "\n").rstrip("\x00\n ") + "\n"
    if not re.search(r"^\[Events\]", text, re.M | re.I):
        ssa = re.search(r"^\[V4 Styles\]", text, re.M | re.I) is not None
        fields = "Marked" if ssa else "Layer"
        text += ("\n[Events]\nFormat: " + fields +
                 ", Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    elif not re.search(r"^\[Events\]\s*\nFormat:", text, re.M | re.I):
        text = re.sub(r"^(\[Events\]\s*\n)", r"\1Format: Layer, Start, End, Style, Name, MarginL, MarginR, "
                      r"MarginV, Effect, Text\n", text, count=1, flags=re.M | re.I)
    return text


def _dialogue(block: bytes, start_ms: int, end_ms: int):
    """Блок Matroska «ReadOrder,Layer,Style,Name,MarginL,MarginR,MarginV,Effect,Text» →
    (порядок, строка Dialogue)"""
    parts = block.decode("utf-8", "replace").rstrip("\x00\r\n").split(",", 8)
    if len(parts) < 9:
        return None
    order = int(parts[0]) if parts[0].strip().isdigit() else 0
    text = parts[8].replace("\r\n", "\\N").replace("\n", "\\N")
    return order, (f"Dialogue: {parts[1]},{_ass_time(start_ms)},{_ass_time(end_ms)},"
                   f"{','.join(parts[2:8])},{text}")


def extract(path, track_number: int, cancelled=lambda: False) -> tuple:
    """(текст .ass, [(имя шрифта, данные)]) дорожки track_number; ValueError — не вышло"""
    with open(path, "rb") as f:
        segment, found = _top_level(f)
        tracks = _parse_tracks(_read_element(f, found[TRACKS][0], TRACKS)) if TRACKS in found else []
        track = next((t for t in tracks if t.number == track_number), None)
        if track is None or not track.is_ass:
            raise ValueError("нет такой дорожки ASS")
        scale = 1_000_000  # нс в единице времени (по умолчанию — миллисекунда)
        info = _read_element(f, found[INFO][0], INFO) if INFO in found else b""
        for eid, pos, size in _elements(info):
            if eid == TIMESTAMP_SCALE:
                scale = _uint(info[pos:pos + size]) or scale
        header = _header_text(_decode(track.private, track.encodings, 2))
        fonts = _fonts(f, found)

        events = []
        if CLUSTER not in found:
            raise ValueError("нет кластеров")
        start = min(found[CLUSTER])
        _scan_clusters(f, start, track, scale, events, cancelled)
    events.sort(key=lambda e: (e[0], e[1]))
    lines = [line for _start, _order, line in events]
    return header + "\n".join(lines) + "\n", fonts


def _fonts(f, found) -> list:
    fonts = []
    for pos in found.get(ATTACHMENTS, [])[:1]:
        data = _read_element(f, pos, ATTACHMENTS, limit=256 << 20)
        for eid, apos, asize in _elements(data):
            if eid != ATTACHED_FILE:
                continue
            name = mime = ""
            body = b""
            for cid, cpos, csize in _elements(data, apos, apos + asize):
                if cid == FILE_NAME:
                    name = data[cpos:cpos + csize].decode("utf-8", "replace")
                elif cid == FILE_MIME:
                    mime = data[cpos:cpos + csize].decode("ascii", "replace").lower()
                elif cid == FILE_DATA:
                    body = data[cpos:cpos + csize]
            if body and (name.lower().endswith(FONT_EXT) or "font" in mime or "opentype" in mime):
                fonts.append((name, body))
    return fonts


def _scan_clusters(f, pos: int, track: Track, scale: int, events: list, cancelled):
    """Пройти все кластеры, собрать реплики дорожки: [(начало, порядок, строка Dialogue)]"""
    ms = scale / 1_000_000
    number = track.number
    while True:
        if cancelled():
            raise ValueError("отменено")
        header = _header(f, pos)
        if header is None:
            return
        element_id, data_pos, size = header
        if element_id != CLUSTER:
            if element_id in TOP_LEVEL and size != UNKNOWN:
                pos = data_pos + size  # Cues, Tags и т. п. между кластерами
                continue
            return
        cluster_end = None if size == UNKNOWN else data_pos + size
        cluster_time = 0
        child = data_pos
        while cluster_end is None or child < cluster_end:
            sub = _header(f, child)
            if sub is None:
                return
            cid, cpos, csize = sub
            if cluster_end is None and cid in TOP_LEVEL:
                break  # кластер неизвестной длины кончился: дальше следующий элемент верхнего уровня
            if csize == UNKNOWN:
                return
            if cid == CLUSTER_TIMESTAMP:
                f.seek(cpos)
                cluster_time = _uint(f.read(csize))
            elif cid == SIMPLE_BLOCK:
                f.seek(cpos)
                head = f.read(min(csize, 12))
                if _vint(head, 0, False)[0] == number:
                    f.seek(cpos)
                    _add_block(f.read(csize), None, cluster_time, ms, track, events)
            elif cid == BLOCK_GROUP:
                f.seek(cpos)
                head = f.read(min(csize, 16))
                bid, bpos = _vint(head, 0, True)
                if bid == BLOCK:
                    bsize, bpos = _vint(head, bpos, False)
                    if _vint(head, bpos, False)[0] == number:
                        f.seek(cpos)
                        group = f.read(csize)
                        block, duration = None, None
                        for gid, gpos, gsize in _elements(group):
                            if gid == BLOCK:
                                block = group[gpos:gpos + gsize]
                            elif gid == BLOCK_DURATION:
                                duration = _uint(group[gpos:gpos + gsize])
                        if block is not None:
                            _add_block(block, duration, cluster_time, ms, track, events)
            child = cpos + csize
        pos = child if cluster_end is None else cluster_end


def _add_block(block: bytes, duration, cluster_time: int, ms: float, track: Track, events: list):
    _number, p = _vint(block, 0, False)
    relative = int.from_bytes(block[p:p + 2], "big", signed=True)
    flags = block[p + 2]
    if flags & 0x06:
        return  # с лейсингом (несколько кадров в блоке) субтитры не пишут
    data = _decode(block[p + 3:], track.encodings, 1)
    start = (cluster_time + relative) * ms
    end = start + (duration or 0) * ms
    if end <= start:
        end = start + 5000  # без длительности — пять секунд, как у mpv
    entry = _dialogue(data, start, end)
    if entry:
        events.append((start, entry[0], entry[1]))


# ---------------------------------------------------------------- кэш и поток

def cache_path(path, track_number: int) -> Path:
    """Файл .ass в кэше для дорожки (папка шрифтов — рядом, <имя>.fonts)"""
    p = Path(path)
    try:
        stat = p.stat()
        key = f"{CACHE_VERSION}|{p.resolve()}|{stat.st_size}|{stat.st_mtime_ns}|{track_number}"
    except OSError:
        key = f"{CACHE_VERSION}|{p}|{track_number}"
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]
    return CACHE_DIR / f"{digest}.ass"


def fonts_dir(ass_path) -> Path:
    return Path(ass_path).with_suffix(".fonts")


def extract_cached(path, track_number: int, cancelled=lambda: False) -> Path:
    """Путь к готовому .ass (из кэша или только что собранному)"""
    target = cache_path(path, track_number)
    if target.exists():
        return target
    text, fonts = extract(path, track_number, cancelled)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    if fonts:
        folder = fonts_dir(target)
        folder.mkdir(exist_ok=True)
        for index, (name, data) in enumerate(fonts):
            safe = re.sub(r'[\\/:*?"<>|]', "_", Path(name).name) or f"font{index}.ttf"
            (folder / safe).write_bytes(data)
    temp = target.with_suffix(".tmp")
    temp.write_text(text, encoding="utf-8-sig")
    temp.replace(target)  # целиком или никак: недописанный файл не попадёт в кэш
    return target


class MkvAssExtractor(QObject):
    """Достать дорожку ASS из MKV в фоне; итог — сигнал ready(ключ, путь .ass или "")"""

    ready = pyqtSignal(object, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._generation = 0

    def start(self, key, path: str, track_number: int):
        self._generation += 1
        generation = self._generation
        threading.Thread(target=self._run, args=(generation, key, path, track_number), daemon=True).start()

    def cancel(self):
        self._generation += 1

    def _run(self, generation, key, path, track_number):
        try:
            result = str(extract_cached(path, track_number, lambda: generation != self._generation))
        except Exception as error:  # битый файл, нет места на диске — останется простой текст
            if generation == self._generation:
                logs.log.warning("Субтитры ASS из MKV (%s, дорожка %s): %s", path, track_number, error)
            result = ""
        if generation == self._generation:
            self.ready.emit(key, result)
