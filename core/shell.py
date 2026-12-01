"""
Показать файл в Проводнике: открыть его папку и выделить его.

Не через «explorer.exe /select,путь»: Qt берёт этот аргумент в кавычки целиком
("/select,C:\\…"), и путь с пробелами Проводник не понимает — открывает «Документы».
SHOpenFolderAndSelectItems получает путь как есть, без разбора командной строки.
"""

import ctypes
import os
from pathlib import Path

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QDesktopServices


def reveal_file(path: str) -> bool:
    """Открыть папку файла с выделенным файлом; True — получилось"""
    native = os.path.normpath(str(Path(path)))
    if os.name == "nt" and os.path.exists(native):
        try:
            shell32 = ctypes.windll.shell32
            shell32.ILCreateFromPathW.restype = ctypes.c_void_p
            shell32.ILCreateFromPathW.argtypes = [ctypes.c_wchar_p]
            shell32.SHOpenFolderAndSelectItems.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                                           ctypes.c_void_p, ctypes.c_uint]
            shell32.ILFree.argtypes = [ctypes.c_void_p]
            ctypes.windll.ole32.CoInitialize(None)  # уже включён Qt — тогда просто ничего
            pidl = shell32.ILCreateFromPathW(native)
            if pidl:
                try:
                    if shell32.SHOpenFolderAndSelectItems(pidl, 0, None, 0) == 0:
                        return True
                finally:
                    shell32.ILFree(pidl)
        except (OSError, AttributeError):
            pass
    # Не вышло (или не Windows) — хотя бы папку
    folder = os.path.dirname(native)
    return os.path.isdir(folder) and QDesktopServices.openUrl(QUrl.fromLocalFile(folder))
