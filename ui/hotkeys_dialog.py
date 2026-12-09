"""
Окно «Горячие клавиши»: все действия и их клавиши (до двух на действие).
Щелчок по клавише — «Нажмите клавишу…», следующее нажатие становится новой клавишей;
Esc — отмена, правый щелчок — убрать клавишу. Клавиша, занятая другим действием,
у него снимается (с подсказкой внизу). Изменения сразу в настройках («hotkeys»)
и сразу работают — главное окно пересоздаёт клавиши по сигналу настроек.
"""

from PyQt6.QtCore import QKeyCombination, Qt, pyqtSignal
from PyQt6.QtGui import QKeySequence
from PyQt6.QtWidgets import (QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                             QVBoxLayout, QWidget)

from core import hotkeys
from core.i18n import bind, tr
from ui.glass import GlassPanel
from ui.glass_button import GlassLook
from ui.styles import T

MODIFIER_KEYS = {Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_Meta,
                 Qt.Key.Key_AltGr, Qt.Key.Key_CapsLock, Qt.Key.Key_unknown}


class KeyButton(QPushButton):
    """Клавиша действия: щелчок — ждать нажатия, правый щелчок — убрать"""

    captured = pyqtSignal(str)   # новая клавиша
    cleared = pyqtSignal()
    capture_started = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.key = ""
        self.capturing = False
        self.setObjectName("key")
        self.setCheckable(True)
        self.setFixedSize(128, 30)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        bind(self, "setToolTip", "Щелчок — задать клавишу, правый щелчок — убрать")
        self.clicked.connect(self._toggle_capture)
        self._show()

    def set_key(self, key: str):
        self.key = key
        self._show()

    def _show(self):
        self.setChecked(self.capturing)
        if self.capturing:
            self.setText(tr("Нажмите клавишу…"))
        else:
            self.setText(hotkeys.display(self.key) if self.key else "—")
        self.setProperty("empty", not self.key and not self.capturing)
        self.style().unpolish(self)
        self.style().polish(self)

    def _toggle_capture(self):
        if self.capturing:
            self.stop_capture()
        else:
            self.capture_started.emit()  # другие кнопки перестают ждать
            self.capturing = True
            self.grabKeyboard()
            self._show()

    def stop_capture(self):
        if self.capturing:
            self.capturing = False
            self.releaseKeyboard()
            self._show()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton:
            self.stop_capture()
            if self.key:
                self.cleared.emit()
            return
        super().mousePressEvent(event)

    def event(self, event):
        # Tab тоже клавиша, а не переход фокуса, пока ждём нажатия
        if self.capturing and event.type() == event.Type.KeyPress:
            self.keyPressEvent(event)
            return True
        return super().event(event)

    def keyPressEvent(self, event):
        if not self.capturing:
            return super().keyPressEvent(event)
        key = Qt.Key(event.key())
        if key in MODIFIER_KEYS:
            return  # ждём саму клавишу
        if key == Qt.Key.Key_Escape and not event.modifiers():
            self.stop_capture()
            return
        mods = event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
                                    | Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier)
        text = hotkeys.normalize(QKeySequence(QKeyCombination(mods, key)).toString(
            QKeySequence.SequenceFormat.PortableText))
        self.stop_capture()
        if text and text not in hotkeys.RESERVED:
            self.captured.emit(text)


class HotkeysDialog(QDialog):
    WIDTH, HEIGHT = 600, 640

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.custom = hotkeys.parse(settings.get("hotkeys"))
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("Lucent")
        screen = (parent.screen() if parent else self.screen()).availableGeometry()
        self.resize(self.WIDTH, min(self.HEIGHT, screen.height() - 60))
        self._drag_from = None

        panel = GlassPanel(self, radius=26, tint_alpha=248)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(panel)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(26, 20, 26, 20)
        layout.setSpacing(10)

        title = QLabel(tr("Горячие клавиши"))
        title.setObjectName("title")
        layout.addWidget(title)
        hint = QLabel(tr("Щёлкните по клавише и нажмите новую. Правый щелчок — убрать, "
                         "Esc — отмена. Esc в полном экране всегда выходит из него."))
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        rows = QWidget()
        rows.setObjectName("rows")
        grid = QGridLayout(rows)
        grid.setContentsMargins(0, 0, 8, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(4)
        self.buttons = {}  # id → [KeyButton, KeyButton]
        for row, (action_id, name, _defaults) in enumerate(hotkeys.ACTIONS):
            label = QLabel(tr(name))
            label.setObjectName("action")
            grid.addWidget(label, row, 0)
            pair = []
            for slot in range(hotkeys.MAX_KEYS):
                button = KeyButton()
                button.captured.connect(lambda key, a=action_id, s=slot: self._assign(a, s, key))
                button.cleared.connect(lambda a=action_id, s=slot: self._clear(a, s))
                button.capture_started.connect(self._stop_all_captures)
                grid.addWidget(button, row, 1 + slot)
                pair.append(button)
            self.buttons[action_id] = pair
        grid.setColumnStretch(0, 1)
        area.setWidget(rows)
        layout.addWidget(area, 1)

        self.status = QLabel("")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        self.reset_button = QPushButton(tr("Сбросить все клавиши"))
        self.reset_button.setObjectName("plain")
        self.reset_button.setFixedHeight(36)
        self.reset_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_button.clicked.connect(self.reset_all)
        GlassLook(self.reset_button)
        self.done_button = QPushButton(tr("Готово"))
        self.done_button.setObjectName("primary")
        self.done_button.setFixedSize(150, 36)
        self.done_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.done_button.clicked.connect(self.accept)
        GlassLook(self.done_button)
        bottom = QHBoxLayout()
        bottom.addWidget(self.reset_button)
        bottom.addStretch()
        bottom.addWidget(self.done_button)
        layout.addLayout(bottom)

        self._refresh()
        self.setStyleSheet(f"""
            QLabel#title {{ color: {T.text}; font-size: 22px; font-weight: 700; }}
            QLabel#hint, QLabel#status {{ color: {T.text_sub}; font-size: 12px; }}
            QLabel#action {{ color: {T.text}; font-size: 13px; }}
            QWidget#rows, QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; }}
            QPushButton#key {{
                background: {T.stroke}; color: {T.text}; border: 1px solid transparent;
                border-radius: 8px; font-size: 13px; font-weight: 600; padding: 0 8px;
            }}
            QPushButton#key:hover {{ border-color: {T.text_muted}; }}
            QPushButton#key[empty="true"] {{ color: {T.text_muted}; font-weight: 400; }}
            QPushButton#key:checked {{ border-color: {T.accent}; color: {T.accent}; }}
            QPushButton#plain, QPushButton#plain:hover, QPushButton#plain:pressed,
            QPushButton#primary, QPushButton#primary:hover, QPushButton#primary:pressed {{
                background: transparent; color: {T.text}; border: none; padding: 0 16px;
                font-size: 13px; font-weight: 600;  /* объём — GlassLook */
            }}
            QPushButton#primary {{ color: {T.accent}; }}
        """)

    # ----- клавиши -----

    def _refresh(self):
        for action_id, pair in self.buttons.items():
            keys = hotkeys.keys(action_id, self.custom)
            for slot, button in enumerate(pair):
                button.set_key(keys[slot] if slot < len(keys) else "")

    def _save(self):
        self.settings.set("hotkeys", hotkeys.serialize(hotkeys.all_keys(self.custom)))

    def _assign(self, action_id: str, slot: int, key: str):
        taken = hotkeys.assign(self.custom, action_id, slot, key)
        self._refresh()
        self._save()
        if taken:
            self.status.setText(tr("Клавиша {} была у «{}» — теперь у «{}»").format(
                hotkeys.display(key), tr(hotkeys.TITLES[taken]), tr(hotkeys.TITLES[action_id])))
        else:
            self.status.setText("")

    def _clear(self, action_id: str, slot: int):
        keys = hotkeys.keys(action_id, self.custom)
        if slot < len(keys):
            del keys[slot]
        self.custom[action_id] = keys
        self._refresh()
        self._save()
        self.status.setText("")

    def _stop_all_captures(self):
        for pair in self.buttons.values():
            for button in pair:
                button.stop_capture()

    def reset_all(self):
        self._stop_all_captures()
        self.custom = {}
        self._refresh()
        self._save()
        self.status.setText(tr("Все клавиши — как по умолчанию"))

    def done(self, result):
        self._stop_all_captures()  # клавиатура не должна остаться захваченной
        super().done(result)

    def closeEvent(self, event):
        self._stop_all_captures()
        super().closeEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.accept()
            return
        super().keyPressEvent(event)

    # ----- перетаскивание за пустое место -----

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_from = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_from is not None:
            self.move(event.globalPosition().toPoint() - self._drag_from)

    def mouseReleaseEvent(self, event):
        self._drag_from = None
