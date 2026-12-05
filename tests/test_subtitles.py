"""Субтитры: разбор файлов, встроенные дорожки, файлы рядом, сдвиг, мини-плеер"""

import shutil

from PyQt6.QtCore import QMimeData, QPointF, Qt, QUrl
from PyQt6.QtGui import QDropEvent

from core.subtitles import SubtitleFile, to_styled_text
from tests.harness import BOXES, MEDIA, TMP, Results, copy_media, new_window, wait, wait_for
from tests.run import finish

R = Results("Субтитры")

R.section("Разбор файлов")
for file, expected in (("ru.srt", "Русская реплика номер 2<br><i>вторая строка</i>"),
                       ("ru1251.srt", "Кириллица 1251 реплика номер 2<br><i>вторая строка</i>"),
                       ("styled.ass", "<b>ASS реплика 2</b><br>с переносом"),
                       ("sub.vtt", "VTT реплика 2")):
    text = SubtitleFile(MEDIA / file).text_at(4200)
    R.check(f"{file}: реплика 2", text == expected, repr(text))
R.check("Между репликами — пусто", SubtitleFile(MEDIA / "ru.srt").text_at(5700) == "")
for raw, expected in ((r"{\b1}ASS {\i1}ж{\i0}{\b0}\Nперенос", "<b>ASS <i>ж</i></b><br>перенос"),
                      ('<font color="#ff0000">к</font> & <3 <v Bob>Hi</v>', '<font color="#ff0000">к</font> &amp; &lt;3 Hi'),
                      (r"{\an8}сверху {\c&H00FFFF&}жёлтый", 'сверху <font color="#FFFF00">жёлтый</font>'),
                      ("a < b > c", "a &lt; b &gt; c"), ("<i>незакрытый", "<i>незакрытый</i>")):
    R.check(f"Разметка: {raw[:24]}", to_styled_text(raw) == expected, repr(to_styled_text(raw)))

videos = TMP / "videos"
embedded = copy_media("embedded.mkv")
plain = copy_media("plain.mp4")
(videos / "Subs").mkdir()
shutil.copy(MEDIA / "ru1251.srt", videos / "plain.ru.srt")
shutil.copy(MEDIA / "en.srt", videos / "Subs" / "plain.en.srt")
shutil.copy(MEDIA / "sub.vtt", TMP / "dropped.vtt")
(TMP / "broken.srt").write_text("nothing", encoding="utf-8")

w = new_window()
st, qp = w.subtitles, w.player.player
shown = lambda frame=None: (frame or w.video_container).rootObject().property("subtitleText")

R.section("Встроенные дорожки")
w.load_video(str(embedded)); wait(1500)
labels = [label for _, label in st.tracks()]
R.check("Три дорожки и «Выкл»", labels == ["Выкл", "Русский — Русские", "English", "Русский — Со стилями"], str(labels))
R.check("Встроенные по умолчанию выключены", st.active is None)
st.select(("embedded", 0)); qp.setPosition(3900); wait(800)
R.check("Текст без тегов ASS, курсив сохранён", shown() == "Русская реплика номер 2<br><i>вторая строка</i>", repr(shown()))
wait_for(lambda: qp.position() > 5750, 4000)
R.check("Конец реплики — текст пропал", shown() == "", repr(shown()))
qp.setPosition(10100); wait(500); qp.setPosition(11550); wait(250)
R.check("Перемотка в паузу между репликами — текст пропал", shown() == "", repr(shown()))
# Встроенную дорожку ASS рисует libass (core/mkv_subs.py); без libass — простой текст от Qt
import core.libass as libass_module  # noqa: E402
real_available = libass_module.available
libass_module.available = lambda: False
st.select(("embedded", 2)); qp.setPosition(7900); wait(800)
R.check("Дорожка ASS без libass: жирный и перенос", shown().startswith("<b>ASS реплика"), repr(shown()))
libass_module.available = real_available
st.select(("embedded", 2))
R.check("Дорожка ASS с libass — рисует она, текста Qt нет", wait_for(lambda: st.styled, 6000) and shown() == "")
st.cycle(); wait(200)
R.check("C — по кругу до «Выкл»", st.active is None and shown() == "")
R.check("Выключение запомнено", w.settings.get("subtitles_enabled") is False)
st.select(("embedded", 0))
R.check("Язык запомнен", w.settings.get("subtitle_language") == "ru")

R.section("Файлы рядом с видео")
w.load_video(str(plain)); wait(1500)
labels = [label for _, label in st.tracks()]
R.check("Найдены рядом и в Subs (сначала рядом)", labels == ["Выкл", "plain.ru.srt", "plain.en.srt"], str(labels))
R.check("Включён файл на запомненном языке", st.active == ("file", 0), str(st.active))
qp.setPosition(4100); wait(500)
R.check("Кодировка 1251 прочитана", shown().startswith("Кириллица 1251 реплика номер 2"), repr(shown()))
w.play_pause(); qp.setPosition(4100); wait(400)
for _ in range(12):
    st.change_delay(50)
wait(200)
R.check("Сдвиг +600 мс", st.delay_ms == 600 and shown() == "", repr(shown()))
st.change_delay(0); wait(200)
R.check("Сброс сдвига", st.delay_ms == 0 and shown().startswith("Кириллица"))
w.play_pause()

R.section("Свой файл")
mime = QMimeData(); mime.setUrls([QUrl.fromLocalFile(str(TMP / "dropped.vtt"))])
w.dropEvent(QDropEvent(QPointF(10, 10), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton,
                       Qt.KeyboardModifier.NoModifier))
qp.setPosition(4100); wait(500)
R.check("Перетащенный .vtt включён", st.active == ("file", 2) and shown().startswith("VTT реплика"), repr(shown()))
BOXES.clear(); w._add_subtitle_file(str(TMP / "broken.srt"))
R.check("Битый файл — сообщение, выбор прежний", BOXES and st.active == ("file", 2))

R.section("Полный экран и мини-плеер")
w.toggle_fullscreen(); wait(1200); qp.setPosition(6100); wait(600)
R.check("Полный экран", shown().startswith("VTT"), repr(shown()))
w.toggle_fullscreen(); wait(1000)
w.enter_mini(); wait(1000); qp.setPosition(8100); wait(700)
R.check("Мини-плеер", shown(w.mini.video).startswith("VTT"), repr(shown(w.mini.video)))
w.exit_mini(); wait(800)

R.section("Выключение и удаление")
st.select(None)
fresh = copy_media("embedded.mkv", "fresh.mkv"); shutil.copy(MEDIA / "ru.srt", videos / "fresh.srt")
w.load_video(str(fresh)); wait(1200)
R.check("Выключили — у нового видео тоже выключены (хоть рядом и .srt)", st.active is None, str(st.active))
w.load_video(str(plain)); wait(1200)
R.check("Своё видео — как у него выбирали (выкл)", st.active is None, str(st.active))
w.subtitles.add_file(str(TMP / "dropped.vtt")); wait(200)
w.load_video(str(fresh)); wait(1200)
w.load_video(str(plain)); wait(1200)
R.check("Своё видео — свой файл подключён снова", st.label(st.active) == "dropped.vtt", str(st.tracks()))
w.remove_from_queue(w.current_file_path); wait(300)
R.check("Убрали видео — субтитры очищены", shown() == "" and st.video is None)
w.close()

finish(R)
