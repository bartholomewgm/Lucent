"""Основное: открытие, управление, очередь, конец видео, полный экран, мини-плеер"""

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest

from tests.harness import BOXES, ERRORS, TMP, Results, copy_media, new_window, wait, wait_for
from tests.run import finish

R = Results("Плеер")
A, B, C = copy_media("plain.mp4", "a.mp4"), copy_media("plain.mp4", "b.mp4"), copy_media("embedded.mkv", "c.mkv")
BAD = TMP / "videos" / "broken.mp4"
BAD.write_bytes(b"not a video" * 1000)

w = new_window()
pl, qp = w.player, w.player.player
pos, playing = qp.position, pl.is_playing
icon = lambda: w.controls.play_button.icon_name
name = lambda: Path(w.current_file_path).name if w.current_file_path else None
queue = lambda: [Path(w.playlist.get_video_path(i)).name for i in range(w.playlist.count())]
loaded = lambda: pl.duration() > 0

R.section("Без видео")
w.play_pause(); wait(200)
R.check("Play без видео ничего не включает", icon() == "play")
w.next_video(); w.prev_video(); w.enter_mini(); w.open_properties(); w.reload_video()
R.check("Остальные кнопки без видео — без ошибок", not ERRORS and not w._mini_active)

R.section("Открытие и очередь")
w.open_files([str(A), str(B), str(C), str(BAD), str(TMP / "nope.mp4")])
R.check("a.mp4 играет", wait_for(lambda: playing() and loaded()))
R.check("Порядок очереди как при открытии", queue() == ["a.mp4", "b.mp4", "c.mkv", "broken.mp4"], str(queue()))
R.check("Полоса перемотки = длительность", w.controls.position_slider.maximum() == pl.duration())

R.section("Пауза и перемотка")
w.play_pause(); wait(250)
R.check("Пауза", not playing() and icon() == "play")
w.play_pause(); wait(250)
R.check("Снова играет", playing() and icon() == "pause")
qp.setPosition(15000); wait(500)
p0 = pos(); w.controls.skip_button.click(); wait(400)
R.check("Вперёд на шаг", 8500 <= pos() - p0 <= 11500, f"{p0}->{pos()}")
p0 = pos(); w.controls.rewind_button.click(); wait(400)
R.check("Назад на шаг", -11000 <= pos() - p0 <= -8500, f"{p0}->{pos()}")
w.controls.position_slider.seek_requested.emit(30000); wait(500)
R.check("Перемотка ползунком", abs(pos() - 30000) < 1500, str(pos()))
pl.backward(10 ** 9); wait(300)
R.check("Назад дальше начала — в начало", pos() < 1500, str(pos()))

R.section("Скорость, формат, громкость")
w.controls.cycle_speed(1)
R.check("] — быстрее", qp.playbackRate() > 1.0, str(qp.playbackRate()))
w.controls.reset_speed()
R.check("Сброс скорости", qp.playbackRate() == 1.0)
before = w.settings.get("aspect_mode"); w.cycle_aspect_mode()
R.check("A — следующий формат", w.settings.get("aspect_mode") != before)
w.settings.set("aspect_mode", "auto")
w.controls.volume_slider.setValue(40)
w.controls.toggle_mute(); wait(50)
R.check("M — без звука", w.controls._muted and pl.audio.volume() == 0)
w.controls.toggle_mute(); wait(50)
R.check("M — звук вернулся", not w.controls._muted and pl.audio.volume() > 0)
w.controls.volume_slider.setValue(0); wait(50)
R.check("Громкость 0 — значок «без звука»", w.controls.mute_button.icon_name == "mute")
w.controls.volume_slider.setValue(40)

R.section("Следующее / предыдущее")
w.next_video()
R.check("N → b", wait_for(lambda: name() == "b.mp4" and loaded()), name())
w.prev_video()
R.check("P → a", wait_for(lambda: name() == "a.mp4" and loaded()), name())
w.playlist.setCurrentRow(2); wait(100)
w.next_video(); wait_for(lambda: name() != "a.mp4")
R.check("«Следующее» — от играющего, не от выделенного", name() == "b.mp4", name())

R.section("Конец видео")
w.load_video(str(A)); wait_for(loaded); wait(300)
w.settings.set("on_end", "next")
qp.setPosition(pl.duration() - 1200)
R.check("«Следующее» → b", wait_for(lambda: name() == "b.mp4", 8000), name())
wait_for(loaded); wait(300)
w.settings.set("on_end", "repeat")
qp.setPosition(pl.duration() - 1200); wait(3000)
R.check("«Повтор» — снова с начала", pos() < 5000 and playing(), f"pos={pos()}")
w.settings.set("on_end", "stop")
qp.setPosition(pl.duration() - 1200); wait(3000)
R.check("«Стоп» — кнопка Play", not playing() and icon() == "play")
w.play_pause(); wait(1200)
R.check("Play после конца — с начала", playing() and pos() < 5000, str(pos()))

R.section("Продолжение с места")
w.settings.set("resume", "always")
w.load_video(str(A)); wait_for(loaded); wait(300)
qp.setPosition(20000); wait(600)
w.load_video(str(B)); wait_for(lambda: name() == "b.mp4" and loaded()); wait(300)
w.load_video(str(A)); wait_for(lambda: pos() > 15000, 5000)
R.check("Возврат к a — с 0:20", abs(pos() - 20000) < 3000, str(pos()))
w.load_video(str(B)); wait_for(lambda: name() == "b.mp4" and loaded()); wait(300)
qp.setPosition(20000); wait(500)
w.load_video(str(A)); wait_for(loaded); wait(300)
w.settings.set("resume", "ask"); BOXES.clear()
w.load_video(str(B)); wait(1200)
R.check("«Спрашивать» задаёт вопрос", any(kind == "question" for kind, _ in BOXES), str(BOXES))
w.settings.set("resume", "always")
qp.setPosition(25000); wait(600)
p0 = pos(); w.reload_video(); wait(1500)
R.check("F5 — то же место", abs(pos() - p0) < 4000, f"{p0}->{pos()}")

R.section("Битый файл")
BOXES.clear()
w.load_video(str(BAD)); wait(2000)
R.check("Одно сообщение об ошибке", len([b for b in BOXES if b[0] == "critical"]) == 1, str(BOXES))
R.check("Кнопка — Play", icon() == "play")
w.load_video(str(A))
R.check("После ошибки другое видео играет", wait_for(lambda: playing() and loaded()))

R.section("Полный экран")
wait(300); g0 = w.geometry()
w.toggle_fullscreen(); wait(1000)
R.check("Полный экран", w.isFullScreen() and not w.controls.isVisible() and w.fs_controls.isVisible())
QTest.keyClick(w, Qt.Key.Key_Escape); wait(1000)
R.check("Esc — обратно, размер тот же", not w.isFullScreen() and w.geometry() == g0 and not w.fs_controls.isVisible())
QTest.keyClick(w, Qt.Key.Key_F); wait(1000)
R.check("F — полный экран (один раз)", w.isFullScreen() and w.video_fullscreen)
QTest.keyClick(w, Qt.Key.Key_F); wait(1000)
# Развёрнутое окно — не полный экран, даже если оно во весь экран (панель задач скрыта:
# тогда Qt сам ставит окну без рамки флаг WindowFullScreen)
normal = w.geometry()
w.title_bar._toggle_maximized(); wait(800)
maximized = w.frameGeometry()
R.check("Развёрнутое окно — не полный экран видео", w.isMaximized() and not w.video_fullscreen
        and w.controls.isVisible() and w.drawer.isVisible() and not w.fs_controls.isVisible(), str(w.windowState()))
w.toggle_fullscreen(); wait(1000)
R.check("Из развёрнутого — в полный экран", w.video_fullscreen and not w.controls.isVisible())
# Выход из полного экрана: окно не должно на мгновение становиться маленьким
sizes = []
from PyQt6.QtCore import QEvent, QObject  # noqa: E402


class _SizeLog(QObject):
    def eventFilter(self, obj, event):
        if obj is w and event.type() in (QEvent.Type.Resize, QEvent.Type.Move):
            sizes.append(w.frameGeometry())
        return False


size_log = _SizeLog()
w.installEventFilter(size_log)
QTest.keyClick(w, Qt.Key.Key_Escape); wait(1000)
w.removeEventFilter(size_log)
R.check("Esc — снова развёрнутое окно", w.isMaximized() and not w.video_fullscreen and w.controls.isVisible())
R.check("…без промежуточного маленького окна", all(g.width() >= maximized.width() for g in sizes),
        [(g.width(), g.height()) for g in sizes])
w.title_bar._toggle_maximized(); wait(800)
R.check("«Свернуть в окно» — прежние размер и место", w.geometry() == normal, (w.geometry(), normal))

R.section("Мини-плеер")
w.showMaximized(); wait(600)
w.enter_mini(); wait(1200)
R.check("Мини открыт, главное свёрнуто", w._mini_active and w.mini.isVisible() and w.isMinimized())
p0 = pos(); wait(1200)
R.check("Видео идёт", pos() > p0 + 700, f"{p0}->{pos()}")
w.exit_mini(); wait(1200)
R.check("Возврат — окно снова развёрнуто", not w._mini_active and w.isMaximized())
w.showNormal(); wait(400)
w.enter_mini(); wait(800)
w.remove_from_queue(w.current_file_path); wait(500)
R.check("Убрали играющее — мини закрыт, всё остановлено",
        not w._mini_active and w.current_file_path is None and not playing() and icon() == "play")
w.play_pause(); wait(300)
R.check("Play после этого ничего не включает", icon() == "play" and not playing())

R.section("Темы, языки, окна")
w.load_video(str(B)); wait_for(loaded)
for theme in ("dark", "light", "gradient"):
    w.settings.set("theme", theme); wait(200)
for lang in ("en", "uk", "ru"):
    w.settings.set("language", lang); wait(200)
w.open_properties(); w.open_settings()
R.check("Без ошибок", not ERRORS)

R.section("Папка-плейлист")
folder = TMP / "folder"
copy_media("plain.mp4", "f1.mp4", folder); copy_media("plain.mp4", "f2.mkv", folder / "sub")
(folder / "pic.jpg").write_bytes(b"x")
w.settings.set("watch_folder", True)
w.settings.set("playlist_folder", str(folder)); wait(400)
R.check("Видео из папки и подпапки, без картинки", "f1.mp4" in queue() and "f2.mkv" in queue() and "pic.jpg" not in queue(), str(queue()))
copy_media("plain.mp4", "f3.webm", folder)
R.check("Новый файл появился", wait_for(lambda: "f3.webm" in queue(), 8000))
(folder / "f1.mp4").unlink()
R.check("Удалённый исчез", wait_for(lambda: "f1.mp4" not in queue(), 8000))
w.settings.set("playlist_folder", ""); wait(300)
R.check("Сброс папки убирает её видео", "f2.mkv" not in queue(), str(queue()))

R.section("Клавиши")
w.activateWindow(); w.setFocus(); wait(200)
if not playing():
    w.play_pause()
was = playing(); QTest.keyClick(w, Qt.Key.Key_Space); wait(300)
R.check("Пробел — пауза", playing() != was)
w.playlist.setFocus(); was = playing(); QTest.keyClick(w.playlist, Qt.Key.Key_Space); wait(300)
R.check("Пробел из плейлиста — тоже", playing() != was)
w.setFocus(); qp.setPosition(10000); wait(300)
p0 = pos(); QTest.keyClick(w, Qt.Key.Key_Right); wait(400)
R.check("→ +5 с", 4000 <= pos() - p0 <= 6500, f"{p0}->{pos()}")

R.section("Закрытие и новый запуск")
w.load_video(str(A)); wait_for(loaded); wait(300)
qp.setPosition(22000); wait(500)
w.controls.volume_slider.setValue(33); w.controls.toggle_mute()
w.close(); wait(400)
w2 = new_window()
R.check("Громкость до «без звука» сохранилась", w2.controls.volume_slider.value() == 33, str(w2.controls.volume_slider.value()))
R.check("Место a сохранилось", abs(w2.history.get_position(str(A)) - 22000) < 2500, str(w2.history.get_position(str(A))))
w2.close()

finish(R)
