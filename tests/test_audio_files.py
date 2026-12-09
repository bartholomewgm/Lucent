"""Озвучка отдельным файлом: поиск рядом с видео, выбор, синхронность со звуком видео, память"""

import shutil

from tests.harness import MEDIA, TMP, Results, copy_media, new_window, wait, wait_for
from tests.run import finish

from core.audio_tracks import EXTERNAL  # noqa: E402
from core.external_audio import audio_label, audio_language, find_sidecar_audio, is_audio_file  # noqa: E402

R = Results("Озвучка файлом")

# Раздача «как у релизов»: видео, озвучка рядом и в папке «RUS Sound/AniLibria»
folder = TMP / "Сериал"
folder.mkdir(parents=True, exist_ok=True)
video = copy_media("plain.mp4", "Серия 01.mp4", folder)
near = folder / "Серия 01.rus.mka"
shutil.copy(MEDIA / "dub_880.mka", near)
studio = folder / "RUS Sound" / "AniLibria"
studio.mkdir(parents=True, exist_ok=True)
in_folder = studio / "Серия 01.ac3"
shutil.copy(MEDIA / "dub_660.ac3", in_folder)
shutil.copy(MEDIA / "dub_880.mka", folder / "Серия 02.mka")  # от другой серии — не подходит

R.section("Поиск")
found = find_sidecar_audio(video)
R.check("Рядом и в папке «RUS Sound» — найдены обе", found == [near, in_folder], [p.name for p in found])
R.check("Озвучка другой серии не подходит", all("02" not in p.name for p in found))
R.check("Язык по имени файла", audio_language(video, near) == "ru")
R.check("Язык по папке «RUS Sound»", audio_language(video, in_folder) == "ru")
R.check("Подпись — папки и пометка в имени", audio_label(video, in_folder) == "RUS Sound / AniLibria (ac3)"
        and audio_label(video, near) == "rus (mka)", (audio_label(video, in_folder), audio_label(video, near)))
R.check("Видео — не озвучка", is_audio_file(near) and not is_audio_file(video))

w = new_window()
w.settings.set("audio_language", "")
w.controls.volume_slider.setValue(60)
w.load_video(str(video))
wait_for(lambda: w.player.is_ready(), 8000)
wait_for(lambda: w.audio.count() == 3, 5000)
audio = w.audio
R.section("Выбор")
R.check("В списке встроенная дорожка и две файлами", audio.count() == 3, audio.tracks())
R.check("Без любимого языка — звук самого видео", audio.active < EXTERNAL and not audio.external.active)

audio.select(EXTERNAL)  # «rus (mka)»
w.player.play()
wait(1500)
ext = audio.external
R.check("Озвучка играет", ext.player.isPlaying())
R.check("Звук видео заглушён, громкость — у озвучки",
        w.player.audio.volume() == 0 and abs(ext.output.volume() - 0.6) < 0.01, (w.player.audio.volume(), ext.output.volume()))
R.check("Идёт вместе с видео", abs(ext.drift()) < 200, ext.drift())
# Озвучку не перематывают без нужды: раньше каждая перемотка давала новое «Loaded/Buffered»,
# а на него — снова перемотка: сотни в секунду, звук «рябил»
seeks = []
real_seek = ext.player.setPosition
ext.player.setPosition = lambda pos: (seeks.append(pos), real_seek(pos))
wait(3000)
del ext.player.setPosition
R.check("За 3 с игры — без лишних перемоток звука", len(seeks) <= 2, len(seeks))
w.player.set_position(20000)
wait(700)
R.check("Перемотка — звук там же", abs(ext.drift()) < 250, ext.drift())
w.player.pause()
wait(400)
R.check("Пауза — и звук на паузе", not ext.player.isPlaying())
w._set_speed(1.5)
w.player.play()
wait(600)
R.check("Скорость — та же", abs(ext.player.playbackRate() - 1.5) < 0.01, ext.player.playbackRate())
wait(1000)
R.check("На 1.5x не расходится", abs(ext.drift()) < 250, ext.drift())
w._set_speed(1.0)
w.controls.volume_slider.setValue(30)
R.check("Ползунок громкости управляет озвучкой", abs(ext.output.volume() - 0.3) < 0.01 and w.player.audio.volume() == 0)

audio.cycle()  # B — следующая: озвучка из «RUS Sound/AniLibria»
wait(600)
R.check("B — следующая озвучка", audio.active == EXTERNAL + 1 and ext.path == in_folder, audio.active)
audio.cycle()  # по кругу — встроенная
wait(400)
R.check("По кругу — снова звук видео", not ext.active and abs(w.player.audio.volume() - 0.3) < 0.01)

R.section("Память")
audio.select(EXTERNAL + 1)
w._save_progress()
other = copy_media("plain.mp4", "Другое.mp4")
w.load_video(str(other))
wait_for(lambda: w.player.is_ready(), 8000)
wait(300)
R.check("Другое видео — без озвучки файлом", not ext.active and audio.count() == 1)
w.load_video(str(video))
wait_for(lambda: w.player.is_ready() and ext.active, 8000)
R.check("Вернулись — та же озвучка", ext.path == in_folder, ext.path)

R.section("Любимый язык")
w.settings.set("audio_language", "ru")
episode2 = copy_media("plain.mp4", "Серия 02.mp4", folder)  # рядом «Серия 02.mka» без языка в имени
ru_dub = folder / "Серия 02.rus.ac3"
shutil.copy(MEDIA / "dub_660.ac3", ru_dub)
w.load_video(str(episode2))
wait_for(lambda: w.player.is_ready(), 8000)
R.check("Встроенной на русском нет — включилась русская озвучка файлом",
        wait_for(lambda: ext.active and ext.path == ru_dub, 4000), ext.path)

R.section("Открыть вручную")
manual = TMP / "Отдельно" / "дубляж.mka"
manual.parent.mkdir(parents=True, exist_ok=True)
shutil.copy(MEDIA / "dub_880.mka", manual)
R.check("Файл из другой папки — добавлен и включён", w.audio.add_file(str(manual)) and ext.path == manual)
R.check("Не звук — отказ", not w.audio.add_file(str(video)))
w.audio.select(0)
w.player.stop()
finish(R)
