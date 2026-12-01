"""Экран «Продолжить просмотр» и системные медиакнопки Windows"""

import ctypes
from ctypes import POINTER, byref, c_int, c_void_p

from tests.harness import Results, copy_media, new_window, wait, wait_for
from tests.run import finish

from core import media_controls as mc  # noqa: E402
from ui.home_screen import time_left_text  # noqa: E402

R = Results("«Продолжить просмотр» и медиакнопки")
names = ["Первый", "Второй", "Третий"]
files = [copy_media("plain.mp4", f"{n}.mp4") for n in names]
done = copy_media("plain.mp4", "Досмотренный.mp4")

R.section("Текст «осталось»")
R.check("Минуты", time_left_text(60000, 15 * 60000) == "Осталось 14 мин", time_left_text(60000, 15 * 60000))
R.check("Часы", time_left_text(0, 125 * 60000) == "Осталось 2 ч 5 мин", time_left_text(0, 125 * 60000))
R.check("Длительность неизвестна", time_left_text(65000, 0) == "Остановились на 1:05")

w = new_window()
R.section("Экран")
R.check("Истории нет — обычная пустая область видео", not w.home.isVisible() and w.video_container.isVisible())
for i, f in enumerate(files):
    w.history.save_video(str(f), 8000 + i * 4000)
    w.history.save_state(str(f), -1, "", 1.0, 40000)
w.history.save_video(str(done), 0)
w.history.save_state(str(done), -1, "", 1.0, 40000)
w._refresh_home(); wait(300)
paths = [card.path.split("\\")[-1] for card in w.home._cards]
R.check("Недосмотренные, последние сверху; досмотренного нет", paths == ["Третий.mp4", "Второй.mp4", "Первый.mp4"], str(paths))
R.check("Видно экран вместо видео", w.home.isVisible() and not w.video_container.isVisible())
R.check("Обложки снялись", wait_for(lambda: all(card.image is not None for card in w.home._cards), 8000))
card = w.home._cards[1]
card.clicked.emit(card.path)
R.check("Клик — видео с места остановки", wait_for(lambda: w.player.player.position() >= 11000, 5000),
        str(w.player.player.position()))
R.check("Во время видео экрана нет", not w.home.isVisible() and w.video_container.isVisible())
w.remove_from_queue(w.current_file_path); wait(300)
R.check("Видео убрали — экран снова", w.home.isVisible())
w.home._cards[0].forget_requested.emit(w.home._cards[0].path); wait(200)
R.check("«Убрать из списка»", len(w.home._cards) == 2, str(len(w.home._cards)))

R.section("Медиакнопки Windows")
m = w.media_controls
R.check("Подключены к окну", m.available)
if m.available:
    w.open_files([str(files[0]), str(files[1])]); wait_for(lambda: w.player.is_playing())
    video = c_void_p()
    mc._call(m._updater, mc.UPDATER_GET_VIDEO_PROPERTIES, byref(video), argtypes=(POINTER(c_void_p),))
    title = c_void_p()
    mc._call(video, 6, byref(title), argtypes=(POINTER(c_void_p),))
    lib = mc._winrt()
    lib.WindowsGetStringRawBuffer.restype = ctypes.c_wchar_p
    lib.WindowsGetStringRawBuffer.argtypes = (c_void_p, c_void_p)
    R.check("Windows знает название", lib.WindowsGetStringRawBuffer(title, None) == "Первый")
    status = c_int()
    mc._call(m._smtc, 6, byref(status), argtypes=(POINTER(c_int),))
    R.check("И что видео играет", status.value == mc.STATUS_PLAYING, str(status.value))
    m.button_pressed.emit(mc.PAUSE); wait(300)
    R.check("Кнопка «Пауза»", not w.player.is_playing())
    mc._call(m._smtc, 6, byref(status), argtypes=(POINTER(c_int),))
    R.check("Windows видит паузу", status.value == mc.STATUS_PAUSED, str(status.value))
    m.button_pressed.emit(mc.PLAY); wait(300)
    R.check("Кнопка «Воспроизведение»", w.player.is_playing())
    m.button_pressed.emit(mc.NEXT)
    R.check("Кнопка «Следующий»", wait_for(lambda: w.current_file_path.endswith("Второй.mp4"), 4000),
            w.current_file_path)
w.close()

finish(R)
