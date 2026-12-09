"""Звуковые дорожки и память видео (дорожки, субтитры, скорость)"""

from tests.harness import Results, copy_media, new_window, wait, wait_for
from tests.run import finish

from PyQt6.QtWidgets import QMenu  # noqa: E402

R = Results("Звуковые дорожки и память видео")
multi = copy_media("multiaudio.mkv")
multi2 = copy_media("multiaudio.mkv", "multi2.mkv")
plain = copy_media("plain.mp4")

w = new_window()
audio, qp = w.audio, w.player.player

R.section("Звуковые дорожки")
w.load_video(str(plain)); wait(1200)
seen = []
QMenu.exec = lambda self, *args: seen.append([a.text() for a in self.actions()])
R.check("Одна дорожка", audio.count() == 1)
w._show_more_menu(w.controls.more_button)
# «Звуковая дорожка» есть и при одной дорожке: в ней — «Загрузить озвучку…»
R.check("Меню «⋯»: скорость, формат, звук, субтитры",
        seen and seen[-1] == ["Скорость", "Формат картинки", "Звуковая дорожка", "Субтитры"], str(seen[-1:]))
R.check("Отдельной кнопки субтитров на панелях нет — только в «⋯»",
        w.controls.subtitle_button.isHidden() and w.fs_controls.subtitle_button.isHidden())
audio_menu = []
from ui.glass import make_glass_menu  # noqa: E402
m = make_glass_menu(w)
w._fill_audio_menu(m)
audio_menu = [a.text() for a in m.actions()]
R.check("Одна дорожка — в подменю только «Загрузить озвучку…»", audio_menu == ["Загрузить озвучку…"], audio_menu)
w.load_video(str(multi)); wait(1500)
R.check("Две дорожки в списке", [label for _, label in audio.tracks()] == ["English", "Русский — Дубляж"], str(audio.tracks()))
w._show_more_menu(w.controls.more_button)
R.check("Две дорожки — пункт «Звуковая дорожка» в меню «⋯»", "Звуковая дорожка" in seen[-1], str(seen[-1]))
R.check("По умолчанию — первая (основная) дорожка", audio.active == 0, str(audio.active))
audio.cycle(); wait(300)
R.check("B — следующая дорожка", audio.active == 1, str(audio.active))
R.check("Язык запомнен (ru)", w.settings.get("audio_language") == "ru")
p0 = qp.position(); wait(800)
R.check("После переключения видео идёт", qp.position() > p0 + 400 and w.player.is_playing())
w.load_video(str(multi2)); wait(1500)
R.check("Другой фильм — сразу русская дорожка", audio.active == 1, str(audio.active))

R.section("Память видео")
w.load_video(str(multi)); wait(1500)
audio.select(0, remember=False)
w.subtitles.add_file(str(copy_media("ru.srt", "x.srt")))
w.controls.cycle_speed(1); wait(100)
qp.setPosition(15000); wait(600)
w.load_video(str(plain)); wait(1200)
w.controls.reset_speed()
w.load_video(str(multi)); wait(1800)
R.check("Звуковая дорожка как у этого видео (English)", audio.active == 0, str(audio.active))
R.check("Субтитры как у этого видео (x.srt)", w.subtitles.label(w.subtitles.active) == "x.srt", str(w.subtitles.active))
R.check("Скорость как у этого видео (1.25x)", qp.playbackRate() == 1.25 and w.controls.speed_button.text() == "1.25x",
        f"{qp.playbackRate()} {w.controls.speed_button.text()}")
R.check("И место остановки", wait_for(lambda: abs(qp.position() - 15000) < 3000, 3000), str(qp.position()))
w.close()

finish(R)
