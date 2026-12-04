"""Во время просмотра экран не гаснет (SetThreadExecutionState), а движение мыши на
другом мониторе не будит панель полноэкранного режима"""

from tests.harness import Results, copy_media, new_window, wait, wait_for  # первым: бэкенд Qt
from tests.run import finish

from PyQt6.QtCore import QPoint  # noqa: E402

import core.keep_awake as keep_awake  # noqa: E402
import ui.main_window as main_window  # noqa: E402

R = Results("Экран не гаснет, второй монитор")
video = copy_media("plain.mp4", "awake.mp4")
w = new_window()

R.section("Экран не гаснет во время просмотра")
R.check("До видео — обычное поведение системы", not keep_awake.is_active())
w.load_video(str(video))
R.check("Видео идёт — экран держим", wait_for(lambda: w.player.is_playing() and keep_awake.is_active(), 5000))
w.play_pause(); wait(400)
R.check("Пауза — отпускаем", not w.player.is_playing() and not keep_awake.is_active())
w.play_pause(); wait(400)
R.check("Снова играет — держим", keep_awake.is_active())

R.section("Полный экран: мышь на другом мониторе")


class FakeCursor:
    point = QPoint(0, 0)

    @staticmethod
    def pos():
        return QPoint(FakeCursor.point)


real_cursor = main_window.QCursor
main_window.QCursor = FakeCursor
w.settings.set("fullscreen_hide_seconds", 1)
FakeCursor.point = w.frameGeometry().center()
w.toggle_fullscreen(); wait(600)
inside = w.frameGeometry().center()
R.check("Без движения панель прячется", wait_for(lambda: not w.fs_controls.isVisible(), 4000))
outside = QPoint(w.frameGeometry().right() + 500, inside.y())  # «второй монитор» справа
for step in range(8):
    FakeCursor.point = outside + QPoint(step * 20, step * 7)
    wait(150)
R.check("Движение за пределами окна панель не показывает", not w.fs_controls.isVisible())
R.check("…и не будит курсор над видео", w._cursor_hidden)
FakeCursor.point = inside + QPoint(30, 30)
R.check("Движение над видео — панель появляется", wait_for(lambda: w.fs_controls.isVisible(), 2000))
w.toggle_fullscreen(); wait(500)
main_window.QCursor = real_cursor

w.close()
R.check("Окно закрыто — экран снова гаснет как обычно", not keep_awake.is_active())

finish(R)
