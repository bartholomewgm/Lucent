"""Субтитры .ass через libass: рисуются картинкой поверх видео — со стилями и положением"""

from tests.harness import Results, copy_media, new_window, wait, wait_for
from tests.run import finish

from core import libass  # noqa: E402

R = Results("Субтитры ASS (libass)")

ASS = """[Script Info]
ScriptType: v4.00+
PlayResX: 640
PlayResY: 360

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,40,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,3,0,2,10,10,20,1
Style: Sign,Arial,36,&H0000FFFF,&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,2,0,7,10,10,10,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:30.00,Default,,0,0,0,,Реплика внизу
Dialogue: 0,0:00:00.00,0:00:30.00,Sign,,0,0,0,,{\\pos(20,20)}ВЫВЕСКА
"""

R.check("libass загружается", libass.available())
video = copy_media("plain.mp4", "Серия.mp4")
sub = video.with_suffix(".ass")
sub.write_text(ASS, encoding="utf-8")

w = new_window()
w.settings.set("subtitles_enabled", True)
w.load_video(str(video))
wait_for(lambda: w.player.is_ready(), 8000)
w.player.play()
wait(1500)
root = w.video_container.rootObject()
R.check("Файл .ass рядом — рисует libass", w.subtitles.ass_path == sub, w.subtitles.ass_path)
R.check("Простого текста нет — только картинка", w.subtitles.text == "" and root.property("assSource").startswith("image://ass/"),
        (w.subtitles.text, root.property("assSource")))

image = w.video_container._ass_images.image
pr = w.video_container.picture_rect()
dpr = w.video_container.devicePixelRatioF()
R.check("Картинка субтитров — размер видимой картинки", abs(image.width() - pr.width() * dpr) <= 2, (image.size(), pr))


def coloured(img, x0, y0, x1, y1, test):
    return sum(1 for y in range(int(y0), int(y1), 3) for x in range(int(x0), int(x1), 3) if test(img.pixelColor(x, y)))


iw, ih = image.width(), image.height()
white = coloured(image, iw * 0.3, ih * 0.8, iw * 0.7, ih, lambda c: c.alpha() > 200 and c.red() > 200 and c.blue() > 200)
yellow = coloured(image, 0, 0, iw * 0.4, ih * 0.2, lambda c: c.alpha() > 200 and c.red() > 200 and c.blue() < 80)
R.check("Реплика внизу — белым", white > 10, white)
R.check("Вывеска — жёлтым, в левом верхнем углу (\\pos)", yellow > 10, yellow)
middle = coloured(image, iw * 0.3, ih * 0.4, iw * 0.7, ih * 0.6, lambda c: c.alpha() > 0)
R.check("Посередине пусто", middle == 0, middle)

frame = w.video_container.grabFramebuffer()
fx, fy = int(pr.x() + pr.width() * 0.5), int(pr.y() + pr.height() * 0.88)
seen = coloured(frame, fx - 80, fy - 20, fx + 80, fy + 20, lambda c: c.red() > 230 and c.green() > 230 and c.blue() > 230)
R.check("На экране поверх видео", seen > 5, seen)

R.section("Мини-плеер")
w.enter_mini()
wait(1200)
R.check("В мини-плеере рисует он, главное окно — нет",
        w.mini.video.rootObject().property("assSource").startswith("image://ass/") and root.property("assSource") == "")
w.exit_mini()
wait(800)
R.check("Вернулись — снова в главном окне", root.property("assSource").startswith("image://ass/"))

R.section("Выключить и без libass")
w.subtitles.select(None)
wait(300)
R.check("Субтитры выключили — картинка убрана", root.property("assSource") == "" and w.subtitles.ass_path is None)
real = libass.available
libass.available = lambda: False
w.subtitles.select(("file", 0))
wait(600)
R.check("Без libass — .ass простым текстом, как раньше", w.subtitles.ass_path is None and "Реплика" in w.subtitles.text,
        w.subtitles.text)
libass.available = real
w.player.stop()
finish(R)
