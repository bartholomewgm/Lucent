"""Вид субтитров: размер, цвет букв, жирный, прозрачность подложки, обводка, высота —
в настройках с предпросмотром, сразу на видео (и в мини-плеере), сброс по умолчанию,
перенос старых настроек (мелкий/средний/крупный, подложка вкл/выкл)"""

import shutil

from tests.harness import Results, copy_media, new_window, wait, wait_for  # первым: бэкенд Qt
from tests.harness import MEDIA
from tests.run import finish

from PyQt6.QtCore import QPoint, QSettings, Qt  # noqa: E402
from PyQt6.QtGui import QColor  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402

from core.settings import SUBTITLE_STYLE_KEYS, Settings  # noqa: E402

R = Results("Вид субтитров")

R.section("Старые настройки переносятся")
store = QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, "Lucent", "Lucent")
store.setValue("subtitle_size", "large")
store.setValue("subtitle_background", False)
store.sync()
settings = Settings()
R.check("«Крупный» → 130 %", settings.get("subtitle_scale") == 130, settings.get("subtitle_scale"))
R.check("Без подложки → непрозрачность 0", settings.get("subtitle_bg_opacity") == 0)
R.check("Старые ключи убраны", not store.contains("subtitle_size") and not store.contains("subtitle_background"))
settings.reset(SUBTITLE_STYLE_KEYS)
R.check("Сброс — значения по умолчанию",
        all(settings.get(k) == Settings.DEFAULTS[k] for k in SUBTITLE_STYLE_KEYS))

R.section("На видео")
video = copy_media("plain.mp4", "styled.mp4")
shutil.copy(MEDIA / "ru.srt", video.with_suffix(".srt"))
w = new_window()
w.load_video(str(video))
root = w.video_container.rootObject()
w.player.player.setPosition(3000)
R.check("Субтитры показаны", wait_for(lambda: root.property("subtitleText") != "", 6000), root.property("subtitleText"))
R.check("По умолчанию: белые, обычный размер, подложка 70 %, без обводки",
        QColor(root.property("subtitleColor")).name() == "#ffffff" and root.property("subtitleScale") == 1.0
        and abs(root.property("subtitleBackgroundOpacity") - 0.7) < 1e-6 and not root.property("subtitleOutline"))
w.settings.set("subtitle_scale", 150)
w.settings.set("subtitle_color", "#ffe14d")
w.settings.set("subtitle_bold", True)
w.settings.set("subtitle_bg_opacity", 30)
w.settings.set("subtitle_outline", True)
w.settings.set("subtitle_position", 15)
wait(100)
R.check("Размер ×1.5", abs(root.property("subtitleScale") - 1.5) < 1e-6, root.property("subtitleScale"))
R.check("Жёлтые буквы", QColor(root.property("subtitleColor")).name() == "#ffe14d")
R.check("Жирный", root.property("subtitleBold"))
R.check("Подложка 30 %", abs(root.property("subtitleBackgroundOpacity") - 0.3) < 1e-6)
R.check("Обводка", root.property("subtitleOutline"))
R.check("Выше над краем", abs(root.property("subtitlePosition") - 0.15) < 1e-6)
w.settings.set("subtitle_color", "not a colour")
wait(50)
R.check("Неправильный цвет — белый, без ошибки", QColor(root.property("subtitleColor")).name() == "#ffffff")
w.settings.set("subtitle_color", "#ffe14d")

w.enter_mini(); wait(1200)
mroot = w.mini.video.rootObject()
R.check("В мини-плеере — тот же вид", abs(mroot.property("subtitleScale") - 1.5) < 1e-6
        and QColor(mroot.property("subtitleColor")).name() == "#ffe14d" and mroot.property("subtitleBold"))
w.exit_mini(); wait(800)

R.section("Окно настроек")
from ui.settings_dialog import ColorSwatches, PercentSlider, SettingsDialog, ToggleSwitch  # noqa: E402
dialog = SettingsDialog(w.settings, w)
dialog.show()
wait(300)
controls = dialog.subtitle_controls
R.check("Все настройки вида на месте", set(controls) == set(SUBTITLE_STYLE_KEYS), sorted(controls))
R.check("Показывают текущие значения",
        controls["subtitle_scale"].value() == 150 and controls["subtitle_color"].value() == "#ffe14d"
        and controls["subtitle_bold"].isChecked() and controls["subtitle_bg_opacity"].value() == 30
        and controls["subtitle_outline"].isChecked() and controls["subtitle_position"].value() == 15)
R.check("Размер — в процентах", controls["subtitle_scale"].label.text() == "150%", controls["subtitle_scale"].label.text())
swatches = controls["subtitle_color"]
QTest.mouseClick(swatches, Qt.MouseButton.LeftButton, pos=swatches._rect(3).center().toPoint())
R.check("Клик по кружку — цвет сменился", w.settings.get("subtitle_color") == "#7fd8ff"
        and QColor(root.property("subtitleColor")).name() == "#7fd8ff", w.settings.get("subtitle_color"))
opacity = controls["subtitle_bg_opacity"]
QTest.mouseClick(opacity, Qt.MouseButton.LeftButton, pos=QPoint(0, opacity.height() // 2))
R.check("Подложка до нуля — «Выкл», на видео обводка",
        opacity.label.text() == "Выкл" and root.property("subtitleBackgroundOpacity") == 0)
size = controls["subtitle_scale"]
QTest.mouseDClick(size, Qt.MouseButton.LeftButton, pos=QPoint(5, size.height() // 2))
R.check("Двойной клик по ползунку — 100 %", w.settings.get("subtitle_scale") == 100, w.settings.get("subtitle_scale"))
preview = dialog.subtitle_preview
image = preview.grab().toImage()
R.check("Предпросмотр нарисован", not image.isNull() and preview.isVisible())

from PyQt6.QtWidgets import QPushButton  # noqa: E402
reset = [b for b in dialog.findChildren(QPushButton) if b.text() == "Сбросить вид субтитров"]
R.check("Кнопка «Сбросить вид субтитров»", len(reset) == 1)
reset[0].click()
wait(400)
R.check("Сброс: все настройки по умолчанию",
        all(w.settings.get(k) == Settings.DEFAULTS[k] for k in SUBTITLE_STYLE_KEYS),
        {k: w.settings.get(k) for k in SUBTITLE_STYLE_KEYS})
R.check("…и в окне настроек",
        controls["subtitle_scale"].value() == 100 and controls["subtitle_color"].value() == "#ffffff"
        and not controls["subtitle_bold"].isChecked() and controls["subtitle_bg_opacity"].value() == 70
        and not controls["subtitle_outline"].isChecked() and controls["subtitle_position"].value() == 6)
R.check("…и на видео",
        root.property("subtitleScale") == 1.0 and QColor(root.property("subtitleColor")).name() == "#ffffff"
        and not root.property("subtitleBold") and abs(root.property("subtitleBackgroundOpacity") - 0.7) < 1e-6
        and abs(root.property("subtitlePosition") - 0.06) < 1e-6)
R.check("Остальные настройки субтитров сброс не трогает", w.settings.get("subtitle_autoload"))
dialog.close()
assert isinstance(controls["subtitle_bold"], ToggleSwitch) and isinstance(swatches, ColorSwatches)
assert isinstance(size, PercentSlider)
w.close()

finish(R)
