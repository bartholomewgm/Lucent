"""Окно настроек: размер по умолчанию, тянуть за края, размер запоминается"""

import ctypes

from PyQt6.QtCore import QPoint, Qt

from tests.harness import Results, new_window, wait
from tests.run import finish

from ui.settings_dialog import SettingsDialog  # noqa: E402

R = Results("Окно настроек")
w = new_window()
screen = w.screen().availableGeometry()

dialog = SettingsDialog(w.settings, w)
dialog.show()
dialog.activateWindow()
wait(300)
R.check("По умолчанию не выше 640", dialog.height() <= SettingsDialog.HEIGHT, dialog.height())
R.check("И не выше экрана", dialog.height() <= screen.height() - 40)

# Настоящий курсор Windows: QTest.mouseMove не всегда доходит до окна без рамки
user32 = ctypes.windll.user32


def cursor_at(pos):
    g = dialog.mapToGlobal(pos)
    for dx in (4, 0):
        user32.SetCursorPos(g.x() + dx, g.y())
        wait(80)
    return dialog.panel.cursor().shape()


w_, h_ = dialog.width(), dialog.height()
for name, pos, cursor in (
    ("нижний край", QPoint(w_ // 2, h_ - 3), Qt.CursorShape.SizeVerCursor),
    ("правый край", QPoint(w_ - 3, h_ // 2), Qt.CursorShape.SizeHorCursor),
    # В самом углу скругление прозрачно — угол берут у края рядом с ним
    ("правый нижний угол", QPoint(w_ - 3, h_ - 20), Qt.CursorShape.SizeFDiagCursor),
    ("левый нижний угол", QPoint(20, h_ - 3), Qt.CursorShape.SizeBDiagCursor),
    ("вдали от краёв", QPoint(w_ // 2, 40), Qt.CursorShape.ArrowCursor),
):
    shape = cursor_at(pos)
    R.check(f"Курсор: {name}", shape == cursor, shape)



def drag(start, delta):
    """Нажать настоящей мышью в точке окна и протянуть"""
    g = dialog.mapToGlobal(start)
    user32.SetCursorPos(g.x() + 3, g.y())
    wait(60)
    user32.SetCursorPos(g.x(), g.y())
    wait(100)
    user32.mouse_event(0x0002, 0, 0, 0, 0)  # левая кнопка вниз
    wait(150)
    for i in range(1, 11):
        user32.SetCursorPos(g.x() + delta.x() * i // 10, g.y() + delta.y() * i // 10)
        wait(30)
    user32.mouse_event(0x0004, 0, 0, 0, 0)  # отпустить
    wait(300)


size = dialog.size()
drag(QPoint(dialog.width() // 2, dialog.height() - 3), QPoint(0, -150))
R.check("Тянем нижний край — окно ниже", dialog.height() == size.height() - 150, dialog.size())
drag(QPoint(dialog.width() - 3, dialog.height() // 2), QPoint(120, 0))
R.check("Тянем правый край — окно шире", dialog.width() == size.width() + 120, dialog.size())
before = dialog.pos()
drag(QPoint(dialog.width() // 2, 30), QPoint(60, 40))
R.check("За пустое место окно по-прежнему двигается", dialog.pos() == before + QPoint(60, 40)
        and dialog.width() == size.width() + 120, (before, dialog.pos()))

dialog.resize(700, 420)
wait(100)
R.check("Размер меняется, содержимое прокручивается", dialog.size().width() == 700 and dialog.size().height() == 420)
dialog.resize(100, 100)
R.check("Меньше минимума не сжимается", dialog.width() >= SettingsDialog.MIN_SIZE[0]
        and dialog.height() >= SettingsDialog.MIN_SIZE[1], dialog.size())
dialog.resize(700, 420)
dialog.accept()
wait(100)
R.check("Размер записан в настройки", (w.settings.get("settings_width"), w.settings.get("settings_height")) == (700, 420))

again = SettingsDialog(w.settings, w)
again.show()
wait(300)
R.check("Открыли снова — тот же размер", (again.width(), again.height()) == (700, 420), again.size())
again.reject()
w.settings.set("settings_width", 0)
w.settings.set("settings_height", 0)

finish(R)
