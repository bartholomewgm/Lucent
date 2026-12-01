"""
Журнал ошибок: %APPDATA%\\Lucent\\logs (из исходников — database\\logs), рядом с историей.

lucent.log — запуск (версии), непойманные исключения, ошибки плеера, предупреждения Qt;
не больше 1 МБ и три старые копии. crash.log — жёсткие падения процесса (access
violation и т. п.): Python в этот момент уже не работает, след оставляет faulthandler.
Пользователь может прислать эту папку, если что-то сломалось.
"""

import faulthandler
import logging
import logging.handlers
import platform
import threading
from datetime import datetime

log = logging.getLogger("lucent")
_crash_file = None
previous_crash = ""  # текст faulthandler, если прошлый запуск упал (см. setup)

_START = "--- запуск"
_EXIT = "--- выход"

# Шум Qt, который не говорит об ошибке
_QT_NOISE = ("Using Qt multimedia with FFmpeg", "propagateSizeHints", "QFont::", "Populating font family")


def log_dir():
    import core.history as history  # путь к базе тесты подменяют — читаем на месте
    return history._DB_PATH.parent / "logs"


def setup():
    """Включить журнал; вызывать как можно раньше (до окна). Повторный вызов — ничего"""
    global _crash_file
    if log.handlers:
        return
    folder = log_dir()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(folder / "lucent.log", maxBytes=1 << 20,
                                                       backupCount=3, encoding="utf-8")
    except OSError:
        return  # нет доступа к папке — работаем без журнала
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    try:
        crash = folder / "crash.log"
        if crash.exists() and crash.stat().st_size > 256 * 1024:
            crash.replace(folder / "crash.old.log")
        _find_previous_crash(crash)
        _crash_file = open(crash, "a", encoding="utf-8")
        # Строка-метка: к какому запуску относится падение ниже
        _crash_file.write(f"{_START} {datetime.now():%Y-%m-%d %H:%M:%S}\n")
        _crash_file.flush()
        faulthandler.enable(file=_crash_file, all_threads=True)
    except OSError:
        pass
    threading.excepthook = lambda args: log_exception(args.exc_type, args.exc_value, args.exc_traceback)

    from PyQt6.QtCore import QT_VERSION_STR, qInstallMessageHandler
    from core.version import APP_VERSION
    log.info("Lucent %s | Windows %s | Python %s | Qt %s", APP_VERSION, platform.version(),
             platform.python_version(), QT_VERSION_STR)
    qInstallMessageHandler(_qt_message)


def _find_previous_crash(crash):
    """Прошлый запуск упал: после его метки есть след faulthandler, а метки выхода нет.
    Без метки выхода не считаем — Windows иногда пишет туда и пойманные исключения"""
    global previous_crash
    try:
        text = crash.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    last = text[text.rfind(_START):] if _START in text else text
    if _EXIT not in last and ("fatal exception" in last.lower() or "fatal python error" in last.lower()):
        previous_crash = last


def mark_exit():
    """Программа закрылась сама — следующий запуск не примет её за упавшую"""
    if _crash_file is not None:
        faulthandler.disable()
        _crash_file.write(f"{_EXIT}\n")
        _crash_file.flush()


def _qt_message(mode, context, message):
    from PyQt6.QtCore import QtMsgType
    if mode in (QtMsgType.QtDebugMsg, QtMsgType.QtInfoMsg) or message.startswith(_QT_NOISE):
        return
    level = logging.WARNING if mode == QtMsgType.QtWarningMsg else logging.ERROR
    log.log(level, "Qt: %s", message)


def log_exception(kind, value, tb):
    log.error("Необработанная ошибка", exc_info=(kind, value, tb))

