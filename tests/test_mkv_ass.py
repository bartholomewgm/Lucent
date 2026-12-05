"""Встроенные в MKV субтитры ASS рисует libass: дорожка достаётся из файла (core/mkv_subs.py)
со стилями, положением и шрифтами из вложений; пока готовится — простой текст от Qt"""

import shutil
import time
import zlib

from tests.harness import MEDIA, TMP, Results, copy_media, new_window, wait, wait_for  # первым: бэкенд Qt
from tests.run import finish

import core.mkv_subs as mkv_subs  # noqa: E402
from core.libass import AssRenderer  # noqa: E402
from core.subtitle_tracks import EMBEDDED  # noqa: E402

R = Results("Встроенные ASS из MKV")


R.section("Разбор MKV")
mkv = MEDIA / "styled.mkv"
tracks = mkv_subs.subtitle_tracks(mkv)
R.check("Три дорожки субтитров по порядку", [(t.codec, t.name) for t in tracks] ==
        [("S_TEXT/ASS", "Надписи"), ("S_TEXT/UTF8", ""), ("S_TEXT/ASS", "Диалоги")], tracks)
R.check("ASS — только первая и третья", [t.is_ass for t in tracks] == [True, False, True])
text, fonts = mkv_subs.extract(mkv, tracks[2].number)
R.check("Заголовок со стилями", "[V4+ Styles]" in text and "Style: Sign,Inter" in text)
R.check("Реплики с временем", "Dialogue: 0,0:00:02.00,0:00:03.50,Default,,0,0,0,,Диалог 1" in text)
R.check("Теги на месте (\\pos)", "{\\pos(320,40)}Вывеска" in text)
R.check("Шрифт из вложений", len(fonts) == 1 and fonts[0][0].endswith("Inter-Bold.ttf") and fonts[0][1][:4] in
        (b"\x00\x01\x00\x00", b"OTTO", b"true"), [n for n, _ in fonts])
R.check("Не MKV — пусто, без ошибки", mkv_subs.subtitle_tracks(MEDIA / "plain.mp4") == [])
try:
    mkv_subs.extract(mkv, tracks[1].number)
    R.check("Дорожка не ASS — отказ", False)
except ValueError:
    R.check("Дорожка не ASS — отказ", True)
R.check("Сжатие zlib снимается", mkv_subs._decode(zlib.compress(b"abc"), [(1, 0, b"")], 1) == b"abc")
R.check("Отрезанный заголовок возвращается", mkv_subs._decode(b"rest", [(1, 3, b"0,0,")], 1) == b"0,0,rest")
R.check("Без [Events] в заголовке — добавляется", "[Events]\nFormat: Layer, Start" in
        mkv_subs._header_text(b"[Script Info]\nScriptType: v4.00+\n"))
R.check("Время ASS", mkv_subs._ass_time(3723456) == "1:02:03.46")

started = time.time()
first = mkv_subs.extract_cached(mkv, tracks[2].number)
R.check("В кэш: файл .ass и папка шрифтов", first.exists() and (mkv_subs.fonts_dir(first) / "Inter-Bold.ttf").exists())
started = time.time()
R.check("Второй раз — из кэша, тот же файл", mkv_subs.extract_cached(mkv, tracks[2].number) == first
        and time.time() - started < 0.05)

renderer = AssRenderer(first)
R.check("libass подключила шрифт из вложения", renderer.fonts == 1, renderer.fonts)
renderer.set_size(640, 360, 640, 360)
with_font = renderer.render(3000)
plain = TMP / "nofont.ass"
shutil.copy(first, plain)
other = AssRenderer(plain)
other.set_size(640, 360, 640, 360)
without_font = other.render(3000)
R.check("Со шрифтом из MKV картинка другая, чем без него",
        with_font is not None and without_font is not None and with_font != without_font)
renderer.close(); other.close()

R.section("В плеере")
video = copy_media("styled.mkv", "Серия 01.mkv")
w = new_window()
w.settings.set("subtitle_language", "ru")
w.load_video(str(video))
subs = w.subtitles
R.check("По умолчанию — «Диалоги», а не дорожка надписей",
        wait_for(lambda: subs.active == (EMBEDDED, 2), 6000), subs.active)
R.check("Рисует libass", wait_for(lambda: subs.styled, 6000), subs.ass_path)
R.check("Текст Qt выключен", w.player.player.activeSubtitleTrack() == -1 and subs.text == "")
R.check("Шрифт из MKV подключён", w._ass is not None and w._ass.fonts == 1)
root = w.video_container.rootObject()
w.player.player.setPosition(3000)
R.check("Картинка субтитров на видео", wait_for(lambda: root.property("assSource") != "", 4000))
subs.change_delay(100)
R.check("Сдвиг по времени работает и для встроенных ASS", subs.delay_ms == 100)
subs.change_delay(0)

subs.select((EMBEDDED, 1))
R.check("Английские srt — обычный текст от Qt", wait_for(lambda: not subs.styled and subs.text != "", 6000)
        and w.player.player.activeSubtitleTrack() == 1, (subs.styled, subs.text))
subs.select((EMBEDDED, 0))
R.check("«Надписи» — тоже libass", wait_for(lambda: subs.styled, 6000))
R.check("Выбор запомнен для видео", subs.state() == "embedded:0")

w.enter_mini(); wait(1200)
R.check("Мини-плеер рисует их же", w.mini.video._ass is w._ass and w._ass is not None)
w.exit_mini(); wait(600)
R.check("Выключили — libass не рисует", (subs.select(None), not subs.styled)[1])
w.close()

finish(R)
