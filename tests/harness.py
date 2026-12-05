"""
Общее для тестов: настоящее окно Lucent на экране, но с настройками и историей
во временной папке — данные пользователя не трогаются.

Окна сообщений (QMessageBox) подменяются: их текст попадает в BOXES, а тест
не ждёт нажатия кнопки.
"""

import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

os.environ["QT_MEDIA_BACKEND"] = "ffmpeg"  # до любого импорта PyQt
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PyQt6.QtCore import QEventLoop, QSettings, QTimer, qInstallMessageHandler  # noqa: E402
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

from tests.media import ensure_media  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="lucent_test_"))
QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(TMP / "settings"))
# В тестах не ходим в сеть за обновлениями (проверка обновлений — свой тест)
QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, "Lucent", "Lucent").setValue("check_updates", False)
import core.history as history  # noqa: E402
history._DB_PATH = TMP / "history.db"
import core.mkv_subs as mkv_subs  # noqa: E402
mkv_subs.CACHE_DIR = TMP / "subs-cache"  # субтитры из MKV — не в общий %TEMP%\Lucent-subs

ERRORS, BOXES, QT_WARNINGS = [], [], []
sys.excepthook = lambda kind, value, tb: ERRORS.append("".join(traceback.format_exception(kind, value, tb)))
qInstallMessageHandler(lambda _mode, _ctx, msg: QT_WARNINGS.append(msg))

app = QApplication.instance() or QApplication(sys.argv)


def _fake_box(kind):
    def show(_parent, _title, text, *_args, **_kwargs):
        BOXES.append((kind, text))
        return QMessageBox.StandardButton.Yes
    return staticmethod(show)


for _kind in ("warning", "critical", "question", "information"):
    setattr(QMessageBox, _kind, _fake_box(_kind))
# Модальные окна (настройки, свойства) — показать и сразу закрыть
QDialog.exec = lambda self: (self.show(), wait(300), self.close(), 0)[-1]

MEDIA = ensure_media()


def wait(ms: int):
    """Подождать, обрабатывая события (не QTest.qWait — тот спит кусками по 10 мс)"""
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def wait_for(condition, timeout_ms: int = 6000) -> bool:
    deadline = time.time() + timeout_ms / 1000
    while time.time() < deadline:
        if condition():
            return True
        wait(30)
    return False


def copy_media(name: str, to_name: str = None, folder: Path = None) -> Path:
    """Копия тестового файла (у каждой копии своя история)"""
    folder = folder or TMP / "videos"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / (to_name or name)
    shutil.copy(MEDIA / name, target)
    return target


class Results:
    def __init__(self, title: str):
        self.title = title
        self.items = []
        print(f"\n##### {title}", flush=True)

    def section(self, name: str):
        print(f"\n=== {name}", flush=True)

    def check(self, name: str, ok, detail=""):
        self.items.append((name, bool(ok), detail))
        mark = "PASS" if ok else "FAIL"
        print(f"{mark} {name}" + (f"  [{detail}]" if detail else ""), flush=True)

    def failed(self) -> list:
        return [(name, detail) for name, ok, detail in self.items if not ok]


def new_window():
    from ui.main_window import MainWindow
    window = MainWindow()
    window.resize(1100, 700)
    window.move(40, 40)
    window.show()
    wait(500)
    return window
