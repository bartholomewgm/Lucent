"""Главы: чтение из MKV и MP4, «Пропустить вступление», следующая серия с начала титров"""

from tests.harness import MEDIA, TMP, Results, copy_media, new_window, wait, wait_for
from tests.run import finish

from core.chapters import credits_start, intro_skip_target, read_chapters  # noqa: E402

R = Results("Главы")

R.section("Чтение глав")
for name in ("chapters.mkv", "chapters.mp4"):
    chapters = read_chapters(MEDIA / name, 40000)
    titles = [(c.start_ms, c.title) for c in chapters]
    R.check(f"{name}: четыре главы", titles == [(0, "Previously"), (3000, "Opening"), (12000, "Episode"), (34000, "Ending")],
            str(titles))
chapters = read_chapters(MEDIA / "chapters.mkv", 40000)
R.check("Во «Ранее» — пропуск сразу до конца заставки", intro_skip_target(chapters, 1000) == 12000)
R.check("В заставке — тоже до её конца", intro_skip_target(chapters, 5000) == 12000)
R.check("В самой серии — пропуска нет", intro_skip_target(chapters, 20000) is None)
R.check("Титры с 34 с", credits_start(chapters) == 34000)
R.check("Файл без глав и битый файл — пусто", read_chapters(MEDIA / "plain.mp4") == []
        and read_chapters(MEDIA / "ru.srt") == [])

folder = TMP / "show"
ep1 = copy_media("chapters.mkv", "Show.S01E01.mkv", folder)
copy_media("chapters.mkv", "Show.S01E02.mkv", folder)

w = new_window()
qp = w.player.player
root = w.video_container.rootObject()

R.section("Пропустить вступление")
w.load_video(str(ep1)); wait_for(lambda: w.player.duration() > 0); wait(500)
qp.setPosition(4000)
R.check("Во время заставки — кнопка", wait_for(lambda: root.property("skipText") == "Пропустить вступление", 3000))
w.video_container.skip_requested.emit(); wait(800)
R.check("Нажали — сразу после заставки", 12000 <= qp.position() < 15000, str(qp.position()))
R.check("Кнопка пропала", wait_for(lambda: root.property("skipText") == "", 2000))

R.section("Мини-плеер: кнопки на видео нажимаются")
# Мини-плеер говорит Windows «тут заголовок» почти везде (перетаскивание за любое место) —
# раньше клик по «Пропустить вступление» становился перетаскиванием окна
import ctypes  # noqa: E402
from PyQt6.QtCore import QRectF  # noqa: E402
w.enter_mini(); wait(1500)
mini = w.mini
qp.setPosition(4000)
mroot = mini.video.rootObject()
R.check("В мини-плеере — кнопка «Пропустить вступление»",
        wait_for(lambda: mroot.property("skipText") == "Пропустить вступление", 3000))
skip = QRectF(mroot.property("skipRect"))
R.check("Кнопка над панелью управления, внутри окна",
        skip.isValid() and skip.bottom() < mini.height() - 40 and skip.top() > 0, (skip, mini.height()))
center = mini.video.mapToGlobal(skip.center().toPoint())
dpr = mini.devicePixelRatio()
lparam = (round(center.y() * dpr) << 16) | (round(center.x() * dpr) & 0xFFFF)
R.check("Над кнопкой — не «заголовок», клик дойдёт до неё", mini._hit_test(int(mini.winId()), lparam) == 1)
user32 = ctypes.windll.user32
user32.SetCursorPos(round(center.x() * dpr), round(center.y() * dpr)); wait(200)
user32.mouse_event(0x0002, 0, 0, 0, 0); wait(60); user32.mouse_event(0x0004, 0, 0, 0, 0)
R.check("Настоящий клик — вступление пропущено", wait_for(lambda: 12000 <= qp.position() < 16000, 3000), qp.position())
w.exit_mini(); wait(800)

R.section("Титры — следующая серия")
qp.setPosition(33000)
R.check("С началом титров — карточка, видео идёт",
        wait_for(lambda: root.property("nextTitle") != "", 4000) and w.player.is_playing())
R.check("На кнопке — сколько секунд до переключения", root.property("nextWatchText").startswith("Смотреть сейчас · ")
        and root.property("nextWatchText").endswith(" с"), root.property("nextWatchText"))
first = root.property("nextWatchText")
wait(1300)
R.check("Секунды убывают", root.property("nextWatchText") != first, (first, root.property("nextWatchText")))
qp.setPosition(20000); wait(500)
R.check("Перемотали назад из титров — карточка убрана", root.property("nextTitle") == "")
qp.setPosition(34500)
wait_for(lambda: root.property("nextTitle") != "", 4000)
w.video_container.next_cancelled.emit(); wait(200)
R.check("«Отмена» в титрах — видео идёт дальше", root.property("nextTitle") == "" and w.player.is_playing())
R.check("И в конце серии больше не предлагает",
        wait_for(lambda: not w.player.is_playing(), 8000) and root.property("nextTitle") == "")
w.load_video(str(ep1)); wait_for(lambda: w.player.duration() > 0); wait(300)
qp.setPosition(34200)
R.check("Не отменяли — через 5 с включается следующая серия",
        wait_for(lambda: w.current_file_path.endswith("Show.S01E02.mkv"), 9000), w.current_file_path)
w.close()

finish(R)
