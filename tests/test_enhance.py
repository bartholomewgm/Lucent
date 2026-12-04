"""Улучшение картинки: резкость и дебандинг (ui/shaders/enhance.frag)"""

from PyQt6.QtCore import QObject

from tests.harness import MEDIA, QT_WARNINGS, Results, new_window, wait, wait_for
from tests.run import finish

R = Results("Улучшение картинки")
w = new_window()
w.load_video(str(MEDIA / "gradient.mp4"))
wait_for(lambda: w.player.is_ready(), 8000)
wait(1500)
w.player.pause()
wait(600)
frame = w.video_container
root = frame.rootObject()
# Свойство status у ShaderEffect из Python не читать — PyQt роняет процесс; есть shaderReady
R.check("Шейдер загрузился", root.property("shaderReady") is True)
R.check("Эффект есть в сцене", root.findChild(QObject, "enhanced") is not None)


def grab():
    wait(500)
    return frame.grabFramebuffer()


def pixels(img):
    # Градиент (слева сверху) и таблица с краями (в центре)
    return [img.pixelColor(x, y).getRgb() for x, y in ((100, 100), (img.width() // 2, img.height() // 2))]


def visible(img):
    return all(a == 255 for *_, a in pixels(img))


def region(img):
    w_, h_ = img.width(), img.height()
    return [img.pixelColor(x, y).getRgb()[:3] for y in range(h_ // 2 - 40, h_ // 2 + 40, 3)
            for x in range(w_ // 2 - 60, w_ // 2 + 60, 3)]


def changed(a, b):
    return sum(1 for p, q in zip(region(a), region(b)) if p != q)


def gradient_steps(img):
    """Сколько раз соседние пиксели строки отличаются — у ступенек мало и резко, у сглаженного много и плавно"""
    row = [img.pixelColor(x, 60).getRgb()[:3] for x in range(40, 200)]
    return sum(1 for a, b in zip(row, row[1:]) if a != b)


base = grab()
R.check("Выключено — картинка на месте", visible(base), pixels(base))
R.check("По умолчанию выключено", w.settings.get("sharpness_level") == 0 and not w.settings.get("deband"))

w.settings.set("sharpness_level", 100)
sharp = grab()
R.check("Резкость: картинка на месте", visible(sharp), pixels(sharp))
R.check("Резкость меняет края", changed(base, sharp) > 0, changed(base, sharp))

w.settings.set("sharpness_level", 25)
weak = grab()
R.check("Ползунок: слабая резкость меняет меньше сильной", 0 < changed(base, weak) <= changed(base, sharp),
        (changed(base, weak), changed(base, sharp)))
w.settings.set("sharpness_level", 0)
off = grab()
R.check("Выключили — как было", changed(base, off) == 0, changed(base, off))

w.settings.set("deband", True)
deband = grab()
R.check("Дебандинг: картинка на месте", visible(deband), pixels(deband))
R.check("Дебандинг сглаживает ступеньки", gradient_steps(deband) > gradient_steps(base),
        f"{gradient_steps(base)} → {gradient_steps(deband)}")

# Выкл одного и вкл другого в одном такте — раньше картинка пропадала
w.settings.set("deband", False)
w.settings.set("sharpness_level", 35)
w.settings.set("sharpness_level", 0)
w.settings.set("deband", True)
R.check("Переключение в одном такте — картинка на месте", visible(grab()))

R.section("Полный экран и обратно")
w.settings.set("sharpness_level", 100)
frame.set_rounded(False)
R.check("Без скругления — картинка на месте", visible(grab()))
frame.set_rounded(True)
R.check("Снова в окне — картинка на месте", visible(grab()))

R.section("Мини-плеер")
w.enter_mini()
wait(800)
mini_root = w.mini.video.rootObject()
R.check("Настройки переданы мини-плееру", mini_root.property("sharpness") == 1.0 and mini_root.property("deband") is True)
mini_img = w.mini.video.grabFramebuffer()
center = mini_img.pixelColor(mini_img.width() // 2, mini_img.height() // 2).getRgb()
R.check("В мини-плеере видна картинка, а не чёрный кадр", sum(center[:3]) > 30, center)
w.exit_mini()
wait(500)
R.check("После мини-плеера — картинка на месте", visible(grab()))

w.settings.set("sharpness_level", 0)
w.settings.set("deband", False)

R.section("Режим для аниме (Anime4K)")
w.load_video(str(MEDIA / "anime.mp4"))
wait_for(lambda: w.player.is_ready(), 8000)
wait(1500)
w.player.pause()
w.resize(1400, 900)
before_warnings = len(QT_WARNINGS)
plain = grab()
w.settings.set("anime4k_mode", "always")
anime = grab()
R.check("Включился", root.property("animeActive") is True)
R.check("Вход сети — размер видео", root.property("animeSize").toSize().width() == 640, root.property("animeSize"))
R.check("Окно больше видео — с увеличением ×2", root.property("animeUpscale") is True)
R.check("Картинка на месте", visible(anime), pixels(anime))
R.check("Нейросеть меняет картинку", changed(plain, anime) > 0, changed(plain, anime))
# Цвета заливок те же: сеть правит линии, а не перекрашивает (сдвиг картинки дал бы другое)
fill = lambda img: img.pixelColor(img.width() // 2, img.height() // 2).getRgb()
R.check("Заливка того же цвета", all(abs(a - b) <= 4 for a, b in zip(fill(plain), fill(anime))), (fill(plain), fill(anime)))

w.resize(700, 450)
small = grab()
R.check("Маленькое окно — без увеличения", root.property("animeActive") is True and root.property("animeUpscale") is False)
R.check("Маленькое окно — картинка на месте", visible(small))

w.settings.set("sharpness_level", 35)
R.check("Вместе с резкостью — картинка на месте", visible(grab()))
w.settings.set("sharpness_level", 0)

frame.set_rounded(False)
R.check("Без скругления — картинка на месте", visible(grab()))
frame.set_rounded(True)
R.check("Снова в окне — картинка на месте", visible(grab()))

w.resize(1400, 900)
w.settings.set("anime4k_mode", "off")
back = grab()
R.check("Выключили — как было", changed(plain, back) == 0, changed(plain, back))
R.check("Без предупреждений QML", len(QT_WARNINGS) == before_warnings, QT_WARNINGS[before_warnings:][:3])

R.section("Anime4K «Авто»: аниме или нет")
from core.anime_detect import frame_features, looks_like_anime, name_hint  # noqa: E402
R.check("Имя релиза аниме — подсказка", name_hint("D:/[SubsPlease] Sousou no Frieren - 03 (1080p).mkv"))
R.check("Папка «Аниме» — подсказка", name_hint("D:/Аниме/Ванпанчмен/01.mkv"))
R.check("Фильм — без подсказки", not name_hint("D:/Films/Inception.2010.1080p.mkv"))
anime_frame = w.player.video_sink().videoFrame().toImage()
R.check("Кадр аниме — «как аниме»", looks_like_anime(frame_features(anime_frame)), frame_features(anime_frame))


def detect(name):
    w.load_video(str(MEDIA / name))
    wait_for(lambda: w.player.is_ready(), 8000)
    w.player.play()
    decided = wait_for(lambda: w.anime_detector.result is not None, 15000)
    wait(300)
    return decided, w.anime_detector.result


w.settings.set("anime4k_mode", "auto")
decided, result = detect("anime.mp4")
R.check("Аниме — решено за первые секунды", decided)
R.check("Аниме — Anime4K включился сам", result is True and root.property("animeActive") is True)
decided, result = detect("textured.mp4")
R.check("Текстурное видео (как снятое камерой) — не аниме", decided and result is False)
R.check("…и Anime4K не включился", root.property("animeActive") is False)

decided, result = detect("japanese.mkv")
R.check("Японская звуковая дорожка — аниме сразу, даже без «анимешной» картинки", decided and result is True)
R.check("…и Anime4K включился", root.property("animeActive") is True)
detect("textured.mp4")  # дальше — снова «не аниме»

R.section("Выбор в меню видео")
w._toggle_anime_for_series()
wait(300)
R.check("Включили для этого видео вручную", root.property("animeActive") is True)
R.check("Выбор запомнен", any(i.startswith("on:") for i in w.settings.get("anime4k_series")),
        w.settings.get("anime4k_series"))
w.load_video(str(MEDIA / "textured.mp4"))
wait_for(lambda: w.player.is_ready(), 8000)
wait(500)
R.check("Снова открыли — включён сразу, без оценки кадров",
        root.property("animeActive") is True and w.anime_detector.result is None)
w._toggle_anime_for_series()
wait(300)
R.check("Выключили вручную", root.property("animeActive") is False)
w.settings.set("anime4k_mode", "off")
R.check("Режим «Выкл» — выбор в меню не действует", root.property("animeActive") is False)
w.settings.set("anime4k_series", [])
w.player.pause()
R.section("AMD FSR и цвет")
w.load_video(str(MEDIA / "anime.mp4"))
wait_for(lambda: w.player.is_ready(), 8000)
wait(1500)
w.player.pause()
w.resize(1400, 900)
plain = grab()
w.settings.set("fsr", True)
fsr = grab()
R.check("FSR: видео меньше окна — включился", root.property("fsrActive") is True)
def whole_diff(a, b):
    """Сколько точек сетки по всему кадру отличаются — FSR меняет только края"""
    return sum(1 for y in range(0, a.height(), 4) for x in range(0, a.width(), 4)
               if a.pixelColor(x, y).getRgb() != b.pixelColor(x, y).getRgb())


R.check("FSR: картинка на месте и меняется на краях", visible(fsr) and whole_diff(plain, fsr) > 0, whole_diff(plain, fsr))
R.check("FSR: заливка того же цвета", all(abs(a - b) <= 4 for a, b in zip(fill(plain), fill(fsr))))
w.settings.set("anime4k_mode", "always")
grab()
R.check("Вместе с Anime4K FSR не нужен", root.property("animeActive") is True and root.property("fsrActive") is False)
w.settings.set("anime4k_mode", "off")
w.resize(560, 380)
grab()
R.check("Окно не больше видео — FSR не включается", root.property("fsrActive") is False)
w.resize(1400, 900)
w.settings.set("fsr", False)
R.check("FSR выключили — как было", changed(plain, grab()) == 0)

w.settings.set("color_saturation", -50)
gray = fill(grab())
R.check("Насыщенность −50 — серая картинка", max(gray[:3]) - min(gray[:3]) <= 3, gray)
w.settings.set("color_saturation", 0)
w.settings.set("color_brightness", 40)
bright = fill(grab())
R.check("Яркость +40 — светлее", sum(bright[:3]) > sum(fill(plain)[:3]) + 30, (bright, fill(plain)))
w.settings.set("color_brightness", 0)
R.check("Цвет сбросили — как было", changed(plain, grab()) == 0)

R.section("Ползунок резкости в настройках")
from PyQt6.QtCore import QPoint, Qt  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from ui.settings_dialog import PercentSlider, SettingsDialog  # noqa: E402
dialog = SettingsDialog(w.settings, w)
dialog.show()
wait(300)
slider = dialog.findChild(PercentSlider)
R.check("Ползунок есть", slider is not None)
R.check("Выключено — подпись «Выкл»", slider.value() == 0 and slider.label.text() == "Выкл", slider.label.text())
track = slider._track()
QTest.mouseClick(slider, Qt.MouseButton.LeftButton, pos=QPoint(round(track.left() + track.width() * 0.6), slider.height() // 2))
wait(100)
R.check("Клик — значение там, куда нажали", 55 <= w.settings.get("sharpness_level") <= 65, w.settings.get("sharpness_level"))
R.check("Подпись в процентах", slider.label.text() == f"{slider.value()}%", slider.label.text())
R.check("Резкость передана видео", abs(root.property("sharpness") - slider.value() / 100) < 1e-6, root.property("sharpness"))
before = slider.value()
slider.setFocus()
QTest.keyClick(slider, Qt.Key.Key_Right)
R.check("Стрелка вправо — +5", slider.value() == before + 5, slider.value())
QTest.mouseClick(slider, Qt.MouseButton.LeftButton, pos=QPoint(0, slider.height() // 2))
R.check("До упора влево — выключено", w.settings.get("sharpness_level") == 0 and root.property("sharpness") == -1.0)
color = [sl for sl in dialog.findChildren(PercentSlider) if sl is not slider][:4]  # дальше — субтитры
R.check("Четыре ползунка цвета, ноль — «0»", len(color) == 4 and all(sl.label.text() == "0" for sl in color),
        [sl.label.text() for sl in color])
c = color[0]
ct = c._track()
QTest.mouseClick(c, Qt.MouseButton.LeftButton, pos=QPoint(round(ct.left() + ct.width() * 0.75), c.height() // 2))
R.check("Правее центра — плюс", 20 <= w.settings.get("color_brightness") <= 30 and c.label.text().startswith("+"),
        (w.settings.get("color_brightness"), c.label.text()))
QTest.mouseDClick(c, Qt.MouseButton.LeftButton, pos=QPoint(round(ct.left() + ct.width() * 0.75), c.height() // 2))
R.check("Двойной клик — снова 0", w.settings.get("color_brightness") == 0, w.settings.get("color_brightness"))
dialog.close()

finish(R)
