"""
Субтитры ASS/SSA так, как их задумали авторы: шрифты, положение на экране, цвета, обводки,
надписи на вывесках, караоке и анимация. Рисует libass — тот же движок, что в mpv и VLC
(resources/libass: DLL из MSYS2 ucrt64, лицензии — в resources/libass/licenses).

AssRenderer.render(время) отдаёт QImage размера кадра (прозрачный, с субтитрами) — или None,
если с прошлого раза ничего не изменилось. libass выдаёт список масок (8 бит) с цветом;
склеиваем их средствами Qt (DestinationIn + SourceOver), без попиксельной работы в Python.
Шрифты — системные Windows (DirectWrite) и вшитые в сам файл .ass.
"""

import ctypes
import os
import sys
from ctypes import POINTER, c_char_p, c_int, c_longlong, c_size_t, c_ubyte, c_uint32, c_void_p
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QImage, QPainter

from core import logs
from core.subtitles import read_text

ASS_EXTENSIONS = (".ass", ".ssa")
_BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
LIB_DIR = _BASE / "resources" / "libass"
FONTPROVIDER_DIRECTWRITE = 4  # ASS_DefaultFontProvider: NONE, AUTODETECT, CORETEXT, FONTCONFIG, DIRECTWRITE


class ASS_Image(ctypes.Structure):
    pass


ASS_Image._fields_ = [
    ("w", c_int), ("h", c_int), ("stride", c_int),
    ("bitmap", POINTER(c_ubyte)),
    ("color", c_uint32),          # RGBA; A — прозрачность (0 — непрозрачно)
    ("dst_x", c_int), ("dst_y", c_int),
    ("next", POINTER(ASS_Image)),
    ("type", c_int),
]

_lib = None
_tried = False
# Свой обработчик сообщений libass: без него она пишет подробный журнал в консоль
_MESSAGE_CB = ctypes.CFUNCTYPE(None, c_int, c_char_p, c_void_p, c_void_p)
_quiet = _MESSAGE_CB(lambda level, fmt, args, data: None)


def _load():
    """DLL libass (или None, если её нет или она не загрузилась)"""
    global _lib, _tried
    if _tried:
        return _lib
    _tried = True
    dll = LIB_DIR / "libass-9.dll"
    if os.name != "nt" or not dll.exists():
        return None
    try:
        os.add_dll_directory(str(LIB_DIR))  # зависимости (FreeType, HarfBuzz…) лежат рядом
        lib = ctypes.CDLL(str(dll))
    except OSError as error:
        logs.log.warning("libass не загрузилась: %s", error)
        return None
    sig = {
        "ass_library_init": (c_void_p, []),
        "ass_library_done": (None, [c_void_p]),
        "ass_set_extract_fonts": (None, [c_void_p, c_int]),
        "ass_add_font": (None, [c_void_p, c_char_p, c_char_p, c_int]),
        "ass_set_message_cb": (None, [c_void_p, _MESSAGE_CB, c_void_p]),
        "ass_renderer_init": (c_void_p, [c_void_p]),
        "ass_renderer_done": (None, [c_void_p]),
        "ass_set_frame_size": (None, [c_void_p, c_int, c_int]),
        "ass_set_storage_size": (None, [c_void_p, c_int, c_int]),
        "ass_set_fonts": (None, [c_void_p, c_char_p, c_char_p, c_int, c_char_p, c_int]),
        "ass_read_memory": (c_void_p, [c_void_p, c_char_p, c_size_t, c_char_p]),
        "ass_free_track": (None, [c_void_p]),
        "ass_render_frame": (POINTER(ASS_Image), [c_void_p, c_void_p, c_longlong, POINTER(c_int)]),
    }
    for name, (restype, argtypes) in sig.items():
        fn = getattr(lib, name)
        fn.restype, fn.argtypes = restype, argtypes
    _lib = lib
    return lib


def available() -> bool:
    return _load() is not None


def is_ass(path) -> bool:
    return Path(str(path)).suffix.lower() in ASS_EXTENSIONS


class AssRenderer:
    """Один файл .ass/.ssa: картинка субтитров на любой момент времени"""

    def __init__(self, path):
        lib = _load()
        if lib is None:
            raise OSError("libass недоступна")
        self._lib = lib
        self.path = Path(path)
        self._library = lib.ass_library_init()
        lib.ass_set_message_cb(self._library, _quiet, None)
        lib.ass_set_extract_fonts(self._library, 1)  # шрифты, вшитые в сам .ass
        self.fonts = self._add_fonts(self.path.with_suffix(".fonts"))
        self._renderer = lib.ass_renderer_init(self._library)
        lib.ass_set_fonts(self._renderer, None, b"Arial", FONTPROVIDER_DIRECTWRITE, None, 1)
        data = read_text(path).encode("utf-8")  # кодировку угадывает core/subtitles (cp1251 и т. п.)
        self._track = lib.ass_read_memory(self._library, data, len(data), None)
        if not self._track:
            self.close()
            raise ValueError(f"libass не прочитала {path}")
        self._size = (0, 0)
        self._force = True

    def _add_fonts(self, folder: Path) -> int:
        """Шрифты из папки <файл>.fonts (вложения MKV, см. core/mkv_subs.py); libass копирует данные"""
        count = 0
        if folder.is_dir():
            for font in sorted(folder.iterdir()):
                try:
                    data = font.read_bytes()
                except OSError:
                    continue
                self._lib.ass_add_font(self._library, font.name.encode("utf-8"), data, len(data))
                count += 1
        return count

    def set_size(self, width: int, height: int, video_width: int = 0, video_height: int = 0):
        """Размер картинки на экране (в пикселях экрана) и самого видео — для пропорций"""
        if width <= 0 or height <= 0:
            self._size = (0, 0)  # «забыть» размер — следующий set_size нарисует заново
            return
        if (width, height) != self._size:
            self._size = (width, height)
            self._lib.ass_set_frame_size(self._renderer, width, height)
            if video_width and video_height:
                self._lib.ass_set_storage_size(self._renderer, video_width, video_height)
            self._force = True

    def render(self, time_ms: int):
        """QImage субтитров на момент time_ms; None — с прошлого раза ничего не изменилось"""
        if not self._track or self._size == (0, 0):
            return None
        changed = c_int(0)
        image = self._lib.ass_render_frame(self._renderer, self._track, max(0, int(time_ms)), ctypes.byref(changed))
        if not changed.value and not self._force:
            return None
        self._force = False
        canvas = QImage(self._size[0], self._size[1], QImage.Format.Format_ARGB32_Premultiplied)
        canvas.fill(Qt.GlobalColor.transparent)
        painter = QPainter(canvas)
        while image:
            img = image.contents
            if img.w > 0 and img.h > 0:
                mask = QImage(ctypes.string_at(img.bitmap, img.stride * img.h), img.w, img.h,
                              img.stride, QImage.Format.Format_Alpha8)
                c = img.color
                layer = QImage(img.w, img.h, QImage.Format.Format_ARGB32_Premultiplied)
                layer.fill(QColor((c >> 24) & 255, (c >> 16) & 255, (c >> 8) & 255, 255 - (c & 255)))
                lp = QPainter(layer)
                lp.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
                lp.drawImage(0, 0, mask)  # цвет — только там, где есть маска
                lp.end()
                painter.drawImage(img.dst_x, img.dst_y, layer)
            image = img.next
        painter.end()
        return canvas

    def close(self):
        lib = self._lib
        if getattr(self, "_track", None):
            lib.ass_free_track(self._track)
            self._track = None
        if getattr(self, "_renderer", None):
            lib.ass_renderer_done(self._renderer)
            self._renderer = None
        if getattr(self, "_library", None):
            lib.ass_library_done(self._library)
            self._library = None

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass
