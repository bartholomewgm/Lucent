"""
Точка входа в приложение
"""

import os

# КРИТИЧНО: выбор бэкенда ДО импорта PyQt6
os.environ["QT_MEDIA_BACKEND"] = "ffmpeg"

import sys
import traceback
from pathlib import Path

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QMessageBox
from ui.main_window import MainWindow
from core.i18n import tr
from core.single_instance import InstanceServer, is_first_instance, send_to_running
from core import logs, report

APP_NAME = "Lucent"
# В собранном приложении файлы лежат в папке распаковки PyInstaller
_BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
APP_ICON = _BASE_DIR / "resources" / "icons" / "lucent.ico"


def exception_hook(exc_type, exc_value, exc_tb):
    """Глобальный обработчик непойманных исключений"""
    error_msg = ''.join(traceback.format_exception(exc_type, exc_value, exc_tb))
    print(error_msg)
    logs.log_exception(exc_type, exc_value, exc_tb)
    box = QMessageBox(QMessageBox.Icon.Critical, tr("Критическая ошибка"),
                      tr("Программа упала:\n{}").format(error_msg)
                      + "\n\n" + tr("Подробности — в журнале: {}").format(logs.log_dir()))
    send_button = box.addButton(tr("Отправить и закрыть"), QMessageBox.ButtonRole.AcceptRole)
    box.addButton(tr("Закрыть"), QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(send_button)
    box.exec()
    if box.clickedButton() is send_button:
        if report.can_send():
            report.send_exception(exc_type, exc_value, exc_tb)
        else:  # отчёты не настроены — хотя бы заявка на GitHub
            report.report_problem(error_msg)


def main():
    sys.excepthook = exception_hook
    logs.setup()  # журнал ошибок — до всего остального

    if sys.platform == "win32":
        # Своя «личность» процесса — иначе на панели задач значок Python, а не Lucent
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Lucent.VideoPlayer")

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(QIcon(str(APP_ICON)))

    # Файлы из командной строки: «Открыть с помощью», перетаскивание на значок.
    # Пути полные: запущенная копия работает в другой текущей папке
    files = [str(Path(arg).resolve()) for arg in sys.argv[1:] if Path(arg).is_file()]

    # Lucent уже открыт — отдать файлы ему и выйти, второе окно не нужно
    if not is_first_instance():
        send_to_running(files)
        return
    server = InstanceServer()
    server.listen()

    window = MainWindow()
    window.show()
    server.files_received.connect(window.open_external)
    # Перезапуск после обновления из приложения — то же видео, с того же места (история)
    resumed = window.settings.get("resume_after_update")
    if resumed:
        window.settings.set("resume_after_update", "")
        files = files or [resumed]
    window.open_files(files)

    # Прошлый запуск упал так, что окно с ошибкой показать было нельзя, — отчёт сам
    if logs.previous_crash and window.settings.get("send_reports"):
        report.send_crash(logs.previous_crash)

    code = app.exec()
    logs.mark_exit()
    sys.exit(code)


if __name__ == "__main__":
    main()