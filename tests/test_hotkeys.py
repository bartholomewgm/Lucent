"""Горячие клавиши: свои клавиши из настроек, окно «Горячие клавиши», подсказки кнопок"""

from tests.harness import Results, copy_media, new_window, wait, wait_for  # первым: бэкенд Qt
from tests.run import finish

from PyQt6.QtCore import QEvent, Qt  # noqa: E402
from PyQt6.QtGui import QKeyEvent  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from core import hotkeys  # noqa: E402
from ui.hotkeys_dialog import HotkeysDialog  # noqa: E402

R = Results("Горячие клавиши")
video = copy_media("plain.mp4", "hotkeys.mp4")
w = new_window()
w.load_video(str(video))
wait_for(lambda: w.player.is_playing(), 5000)
w.activateWindow(); w.setFocus(); wait(300)


def shortcut_keys():
    return sorted(s.key().toString() for s in w._shortcuts if s.parent() is w)


def press(key, mods=Qt.KeyboardModifier.NoModifier):
    QTest.keyClick(w, key, mods)
    wait(250)


R.section("Модуль")
custom = {}
R.check("По умолчанию у паузы — Пробел и K", hotkeys.keys("play_pause", custom) == ["Space", "K"])
taken = hotkeys.assign(custom, "mute", 0, "K")
R.check("Занятая клавиша снимается у другого действия", taken == "play_pause"
        and hotkeys.keys("play_pause", custom) == ["Space"] and hotkeys.keys("mute", custom)[0] == "K", custom)
R.check("Сохраняются только изменённые", sorted(s.split("=")[0] for s in hotkeys.serialize(
    hotkeys.all_keys(custom))) == ["mute", "play_pause"], hotkeys.serialize(hotkeys.all_keys(custom)))
R.check("Разбор строк настроек", hotkeys.parse(["mute=K|Ctrl+M", "bad=X", "next="]) ==
        {"mute": ["K", "Ctrl+M"], "next": []})
R.check("Цепочка клавиш — не клавиша", hotkeys.normalize("Ctrl+K, Ctrl+C") == "")

R.section("По умолчанию")
R.check("Все клавиши по умолчанию заведены", "Space" in shortcut_keys() and "F" in shortcut_keys(),
        shortcut_keys())
R.check("Подсказка — с клавишей по умолчанию", w.controls.fullscreen_button.toolTip() == "Полный экран (F)",
        w.controls.fullscreen_button.toolTip())
press(Qt.Key.Key_K)
R.check("K — пауза", not w.player.is_playing())
press(Qt.Key.Key_K)
R.check("K — снова играет", w.player.is_playing())

R.section("Свои клавиши")
w.settings.set("hotkeys", ["play_pause=Space|P", "prev=", "fullscreen=F11"])
wait(200)
R.check("K больше не пауза — клавиши пересозданы", "K" not in shortcut_keys() and "P" in shortcut_keys(),
        shortcut_keys())
press(Qt.Key.Key_K)
R.check("K ничего не делает", w.player.is_playing())
press(Qt.Key.Key_P)
R.check("P — пауза", not w.player.is_playing())
press(Qt.Key.Key_P)
R.check("Подсказка кнопки — новая клавиша", w.controls.fullscreen_button.toolTip() == "Полный экран (F11)",
        w.controls.fullscreen_button.toolTip())
R.check("Без клавиши — подсказка без скобок", w.controls.prev_button.toolTip() == "Предыдущее",
        w.controls.prev_button.toolTip())
press(Qt.Key.Key_F)
R.check("F больше не включает полный экран", not w.video_fullscreen)
press(Qt.Key.Key_F11)
R.check("F11 — полный экран", w.video_fullscreen)
press(Qt.Key.Key_Escape)
R.check("Esc — выход всегда", not w.video_fullscreen)
w.apply_language("en")
R.check("Перевод подсказки — тоже с новой клавишей", w.controls.fullscreen_button.toolTip().endswith("(F11)"),
        w.controls.fullscreen_button.toolTip())
w.apply_language("ru")

R.section("Окно «Горячие клавиши»")
w.settings.set("hotkeys", [])
wait(100)
dialog = HotkeysDialog(w.settings, w)
dialog.show(); wait(300)
R.check("Все действия в списке", len(dialog.buttons) == len(hotkeys.ACTIONS))
mute = dialog.buttons["mute"][0]
R.check("Клавиша по умолчанию показана", mute.text() == "M", mute.text())
mute.click(); wait(100)
R.check("Щелчок — ждёт клавишу", mute.capturing and mute.text() == "Нажмите клавишу…")
QApplication.sendEvent(mute, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Control, Qt.KeyboardModifier.ControlModifier))
R.check("Одна Ctrl — ещё ждёт", mute.capturing)
QApplication.sendEvent(mute, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_K, Qt.KeyboardModifier.NoModifier))
wait(200)
R.check("K теперь у «Без звука»", hotkeys.keys("mute") == ["K"], hotkeys.keys("mute"))
R.check("…и снята с паузы, с подсказкой", hotkeys.keys("play_pause") == ["Space"]
        and "K" in dialog.status.text(), dialog.status.text())
R.check("Сразу в настройках и работает", "K" in shortcut_keys() and w.settings.get("hotkeys"),
        w.settings.get("hotkeys"))
snap = dialog.buttons["snapshot"][0]
snap.click()
QApplication.sendEvent(snap, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier))
R.check("Esc — отмена, клавиша прежняя", not snap.capturing and hotkeys.keys("snapshot") == ["Shift+S"])
snap.click()
QApplication.sendEvent(snap, QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_D, Qt.KeyboardModifier.ControlModifier))
R.check("Сочетание с Ctrl", hotkeys.keys("snapshot") == ["Ctrl+D"], hotkeys.keys("snapshot"))
QTest.mouseClick(dialog.buttons["next"][0], Qt.MouseButton.RightButton)
R.check("Правый щелчок — клавиша убрана", hotkeys.keys("next") == [], hotkeys.keys("next"))
dialog.reset_all(); wait(100)
R.check("Сброс — всё по умолчанию", w.settings.get("hotkeys") == [] and hotkeys.keys("play_pause") == ["Space", "K"]
        and dialog.buttons["mute"][0].text() == "M")
dialog.accept(); wait(100)

R.section("Русская раскладка — настоящие нажатия")
# Клавиши — по месту на клавиатуре: в русской раскладке K приходит как «Л», [ — как «Х»,
# Shift+1 — как «!»; раньше окно записывало «Л»/«Shift+!», а [ и ] (скорость) не работали вовсе
import ctypes  # noqa: E402
u32 = ctypes.windll.user32
u32.LoadKeyboardLayoutW.restype = ctypes.c_void_p
u32.ActivateKeyboardLayout.argtypes = [ctypes.c_void_p, ctypes.c_uint]
u32.ActivateKeyboardLayout(u32.LoadKeyboardLayoutW("00000419", 0), 0)


def real_press(vk, mod=None, target=None):
    target = target or w
    u32.SetForegroundWindow(int(target.winId())); wait(150)
    if mod:
        u32.keybd_event(mod, 0, 0, 0)
    u32.keybd_event(vk, 0, 0, 0); u32.keybd_event(vk, 0, 2, 0)
    if mod:
        u32.keybd_event(mod, 0, 2, 0)
    wait(300)


try:
    dialog = HotkeysDialog(w.settings, w)
    dialog.show(); wait(300)
    button = dialog.buttons["snapshot"][0]
    button.click(); wait(100)
    real_press(0x31, 0x10, dialog)  # Shift+1
    R.check("Окно записывает Shift+1, а не «Shift+!»", hotkeys.keys("snapshot") == ["Shift+1"],
            hotkeys.keys("snapshot"))
    button = dialog.buttons["mute"][0]
    button.click(); wait(100)
    real_press(0x4B, None, dialog)  # K
    R.check("…и K, а не «Л»", hotkeys.keys("mute") == ["K"], hotkeys.keys("mute"))
    dialog.reset_all(); dialog.accept(); wait(200)

    w.settings.set("hotkeys", ["mute=Shift+1"]); wait(200)
    muted = w.controls._muted
    real_press(0x31, 0x10)
    R.check("Shift+1 срабатывает в русской раскладке", w.controls._muted != muted)
    real_press(0x31, 0x10)
    w.controls.reset_speed(); wait(100)
    real_press(0xDD)  # ]
    R.check("] (быстрее) срабатывает в русской раскладке", abs(w.player.player.playbackRate() - 1.0) > 0.01,
            w.player.player.playbackRate())
    w.controls.reset_speed()
    w.settings.set("hotkeys", [])
finally:
    u32.ActivateKeyboardLayout(u32.LoadKeyboardLayoutW("00000409", 0), 0)

R.section("Мини-плеер")
w.settings.set("hotkeys", ["mute=X"])
w.enter_mini(); wait(800)
mini_keys = sorted(s.key().toString() for s in w._shortcuts if s.parent() is w.mini)
R.check("В мини-плеере — тоже свои клавиши", "X" in mini_keys and "M" not in mini_keys, mini_keys)
w.exit_mini(); wait(500)
w.settings.set("hotkeys", [])

w.close()
finish(R)
