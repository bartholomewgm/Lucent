"""Сериалы: номер серии из имени, поиск следующей, карточка «Следующая серия»"""

from pathlib import Path

from tests.harness import TMP, Results, copy_media, new_window, wait, wait_for
from tests.run import finish

from core.series import find_next_episode, parse_episode, series_key  # noqa: E402

R = Results("Сериалы")

R.section("Распознавание")
for name, expected in (("Breaking.Bad.S01E02.1080p.WEB-DL.x264.mkv", (1, 2)), ("show 1x03.avi", (1, 3)),
                       ("Сериал - Серия 3.mp4", (1, 3)), ("[Group] Frieren - 03 (1080p).mkv", (1, 3)),
                       ("Show Episode 5.mp4", (1, 5)), ("Друзья s10e17.mkv", (10, 17)),
                       ("Сезон 2 Серия 7.mkv", (2, 7)), ("Интерстеллар (2014) 1080p.mkv", None),
                       ("Movie.2160p.x265.10bit.mkv", None)):
    R.check(f"{name} → {expected}", parse_episode(name) == expected, str(parse_episode(name)))
R.check("Название сериала без качества и номера", series_key("Breaking.Bad.S01E02.1080p.mkv") == "breaking bad")

folder = TMP / "show"
for name in ("Show.S01E01.mp4", "Show.S01E02.mp4", "Show.S02E01.mp4", "Other.S01E02.mp4", "Show.S01E04.mp4"):
    copy_media("plain.mp4", name, folder)
movie = copy_media("plain.mp4", "Фильм.mp4", folder)
nxt = lambda name: Path(find_next_episode(str(folder / name)) or "").name

R.section("Следующая серия")
R.check("E01 → E02 того же сериала, не Other", nxt("Show.S01E01.mp4") == "Show.S01E02.mp4", nxt("Show.S01E01.mp4"))
R.check("E02 → нет E03, через пропуск не прыгает", nxt("Show.S01E02.mp4") == "", nxt("Show.S01E02.mp4"))
R.check("Последняя сезона → S02E01", nxt("Show.S01E04.mp4") == "Show.S02E01.mp4", nxt("Show.S01E04.mp4"))
R.check("Фильм — не сериал", find_next_episode(str(movie)) is None)

w = new_window()
qp = w.player.player
card = lambda: w.video_container.rootObject().property("nextTitle")

R.section("Карточка в конце серии")
w.load_video(str(folder / "Show.S01E01.mp4")); wait_for(lambda: w.player.duration() > 0); wait(300)
qp.setPosition(w.player.duration() - 1000)
R.check("Появилась карточка с номером серии", wait_for(lambda: card() != "", 6000) and "Сезон 1, серия 2" in w.video_container.rootObject().property("nextHeading"), card())
rect = w.video_container.rootObject().property("nextCardRect")
R.check("Карточку видно внутри области видео (а не только передано название)",
        rect.width() > 200 and rect.x() >= 0 and rect.y() >= 0
        and rect.x() + rect.width() <= w.video_container.width(), str(rect))
p0 = w.video_container.rootObject().property("nextProgress"); wait(1500)
p1 = w.video_container.rootObject().property("nextProgress")
R.check("Идёт отсчёт", 0.15 < p1 - p0 < 0.5, f"{p0:.2f}->{p1:.2f}")
R.check("Через 5 с — следующая серия", wait_for(lambda: w.current_file_path.endswith("Show.S01E02.mp4"), 6000)
        and card() == "", w.current_file_path)
R.check("Она играет", wait_for(lambda: w.player.is_playing(), 4000))

w.load_video(str(folder / "Show.S01E04.mp4")); wait_for(lambda: w.player.duration() > 0); wait(300)
qp.setPosition(w.player.duration() - 1000)
wait_for(lambda: card() != "", 6000)
w.video_container.next_cancelled.emit(); wait(300)
R.check("«Отмена» — карточка ушла, видео остановлено", card() == "" and not w.player.is_playing()
        and w.current_file_path.endswith("Show.S01E04.mp4"))
w.load_video(str(folder / "Show.S01E04.mp4")); wait_for(lambda: w.player.duration() > 0); wait(300)
qp.setPosition(w.player.duration() - 1000)
wait_for(lambda: card() != "", 6000)
w.video_container.next_accepted.emit()
R.check("«Смотреть сейчас» — сразу новый сезон", wait_for(lambda: w.current_file_path.endswith("Show.S02E01.mp4"), 3000),
        w.current_file_path)

w.load_video(str(movie)); wait_for(lambda: w.player.duration() > 0); wait(300)
qp.setPosition(w.player.duration() - 1000); wait(3000)
R.check("Фильм — без карточки", card() == "")
w.settings.set("series_autoplay", False)
w.load_video(str(folder / "Show.S01E01.mp4")); wait_for(lambda: w.player.duration() > 0); wait(300)
qp.setPosition(w.player.duration() - 1000); wait(3000)
R.check("Выключено в настройках — без карточки", card() == "")
w.close()

finish(R)
