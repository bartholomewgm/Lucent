"""
Окно настроек в стиле Liquid Glass.
Изменения применяются сразу — как в настройках iOS, без кнопки «Сохранить».
"""

from pathlib import Path

from PyQt6.QtCore import (
    QDate,
    QDateTime,
    QEvent,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    pyqtSignal,
)
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PyQt6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core import autostart
from core.settings import SUBTITLE_STYLE_KEYS
from core.folder_playlist import find_videos
from core.media_formats import VIDEO_EXTENSIONS
from core.version import APP_VERSION
from core import report
from ui.glass import GlassPanel
from ui.anim import SmoothAnimation
from ui.glass_button import GlassLook, paint_glass, paint_glass_shadow
from ui.video_frame import ASPECT_MODES
from ui.styles import T, THEME_NAMES
from core.i18n import LANGUAGES, bind, tr


# Цвета букв субтитров: белый — по умолчанию, жёлтый — классика DVD
SUBTITLE_COLORS = [
    ("Белый", "#ffffff"), ("Жёлтый", "#ffe14d"), ("Светло-серый", "#d0d0d0"),
    ("Голубой", "#7fd8ff"), ("Зелёный", "#8cf08c"), ("Розовый", "#ffa6d2"),
]


class ToggleSwitch(QAbstractButton):
    """Переключатель как в iOS: ручка плавно переезжает, дорожка окрашивается"""

    def __init__(self, checked: bool = False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(46, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._offset = 1.0 if checked else 0.0
        self._from = self._to = self._offset
        self._anim = SmoothAnimation(200, self)
        self._anim.step.connect(lambda t: self.set_offset(self._from + (self._to - self._from) * t))
        self.toggled.connect(self._animate)

    def get_offset(self) -> float:
        return self._offset

    def set_offset(self, value: float):
        self._offset = value
        self.update()

    def _animate(self, checked: bool):
        self._from, self._to = self._offset, (1.0 if checked else 0.0)
        self._anim.start()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        t = self._offset
        off, on = T.color("toggle_off"), T.color("accent")
        track = QColor(
            round(off.red() + (on.red() - off.red()) * t),
            round(off.green() + (on.green() - off.green()) * t),
            round(off.blue() + (on.blue() - off.blue()) * t),
            round(off.alpha() + (on.alpha() - off.alpha()) * t),
        )
        rect = QRectF(self.rect())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        knob = rect.height() - 6
        x = 3 + (rect.width() - knob - 6) * t
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(x, 3, knob, knob))


class PercentSlider(QWidget):
    """Ползунок с подписью справа. Обычный — 0…100 % («Выкл» на нуле); с minimum < 0 —
    от минуса до плюса с нулём посередине (заливка — от центра, двойной клик — снова 0).
    Значение меняется сразу, пока тянут, — результат видно на видео.
    Колесо мыши не трогает: окно настроек прокручивается"""

    changed = pyqtSignal(int)
    TRACK_WIDTH = 150
    KNOB = 18

    def __init__(self, value: int = 0, minimum: int = 0, maximum: int = 100, default: int = None,
                 zero_off: bool = True):
        super().__init__()
        self._min, self._max = minimum, maximum
        # Двойной клик возвращает default; у ±-ползунка по умолчанию — ноль
        self._default = default if default is not None else (0 if minimum < 0 else None)
        self._zero_off = zero_off  # ноль подписан «Выкл»
        self._value = max(minimum, min(maximum, int(value)))
        self.setFixedHeight(28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.label = QLabel()
        self.label.setObjectName("slider_value")
        self.label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.label.setFixedWidth(44)
        self.label.setParent(self)
        self.setFixedWidth(self.TRACK_WIDTH + 8 + self.label.width())
        self._update_label()

    def value(self) -> int:
        return self._value

    def set_value(self, value: int):
        value = max(self._min, min(self._max, int(round(value))))
        if value != self._value:
            self._value = value
            self._update_label()
            self.update()
            self.changed.emit(value)

    def retranslate(self):
        self._update_label()

    def _update_label(self):
        if self._min < 0:
            self.label.setText(f"{self._value:+d}" if self._value else "0")
        else:
            self.label.setText(tr("Выкл") if self._value == 0 and self._zero_off else f"{self._value}%")

    def mouseDoubleClickEvent(self, event):
        if self._default is not None:
            self.set_value(self._default)  # двойной клик — сбросить

    def resizeEvent(self, event):
        self.label.setGeometry(self.TRACK_WIDTH + 8, 0, self.label.width(), self.height())

    def _track(self) -> QRectF:
        half = self.KNOB / 2
        return QRectF(half, self.height() / 2 - 2, self.TRACK_WIDTH - self.KNOB, 4)

    def _value_at(self, x: float) -> int:
        track = self._track()
        return round(self._min + (x - track.left()) / track.width() * (self._max - self._min))

    def _x_of(self, value: int) -> float:
        track = self._track()
        return track.left() + track.width() * (value - self._min) / (self._max - self._min)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.set_value(self._value_at(event.position().x()))  # клик — сразу туда

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.set_value(self._value_at(event.position().x()))

    def keyPressEvent(self, event):
        step = {Qt.Key.Key_Left: -5, Qt.Key.Key_Down: -5, Qt.Key.Key_Right: 5, Qt.Key.Key_Up: 5}.get(event.key())
        if step is None:
            super().keyPressEvent(event)
        else:
            self.set_value(self._value + step)

    def wheelEvent(self, event):
        event.ignore()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = self._track()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(T.color("toggle_off"))
        p.drawRoundedRect(track, 2, 2)
        x = self._x_of(self._value)
        if self._value != 0:
            zero = self._x_of(max(self._min, 0))  # заливка — от нуля: у ±-ползунка от центра
            p.setBrush(T.color("accent"))
            p.drawRoundedRect(QRectF(min(zero, x), track.top(), abs(x - zero), track.height()), 2, 2)
        knob = QRectF(x - self.KNOB / 2, self.height() / 2 - self.KNOB / 2, self.KNOB, self.KNOB)
        p.setBrush(QColor(0, 0, 0, 40))  # мягкая тень
        p.drawEllipse(knob.translated(0, 1))
        p.setBrush(QColor("white"))
        p.setPen(QPen(QColor(0, 0, 0, 30), 0.8))  # на светлой теме ручка не сливается с фоном
        p.drawEllipse(knob)


class ColorSwatches(QWidget):
    """Выбор цвета: ряд кружков, выбранный — в кольце акцентного цвета"""

    changed = pyqtSignal(str)
    SIZE, GAP = 22, 8

    def __init__(self, options, current: str):
        super().__init__()
        self._options = options  # [(название, "#rrggbb")]
        self._value = current.lower()
        self.setFixedSize(len(options) * (self.SIZE + self.GAP) - self.GAP + 6, self.SIZE + 6)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    def value(self) -> str:
        return self._value

    def set_value(self, value: str):
        value = value.lower()
        if value != self._value:
            self._value = value
            self.update()
            self.changed.emit(value)

    def _rect(self, index: int) -> QRectF:
        return QRectF(3 + index * (self.SIZE + self.GAP), 3, self.SIZE, self.SIZE)

    def _index_at(self, pos) -> int:
        for index in range(len(self._options)):
            if self._rect(index).adjusted(-3, -3, 3, 3).contains(QPointF(pos)):
                return index
        return -1

    def mousePressEvent(self, event):
        index = self._index_at(event.position())
        if index >= 0:
            self.set_value(self._options[index][1])

    def mouseMoveEvent(self, event):
        index = self._index_at(event.position())
        self.setToolTip(tr(self._options[index][0]) if index >= 0 else "")

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        for index, (_, color) in enumerate(self._options):
            rect = self._rect(index)
            if color.lower() == self._value:
                p.setPen(QPen(T.color("accent"), 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(rect.adjusted(-2, -2, 2, 2))
                rect = rect.adjusted(2.5, 2.5, -2.5, -2.5)
            p.setPen(QPen(QColor(0, 0, 0, 60), 0.8))  # белый кружок виден и на светлой теме
            p.setBrush(QColor(color))
            p.drawEllipse(rect)


class SubtitlePreview(QWidget):
    """Как будут выглядеть субтитры: тот же расчёт, что в ui/video.qml, на «кадре» 16:9"""

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.setFixedHeight(150)
        settings.changed.connect(lambda key, _value: key.startswith("subtitle_") and self.update())

    def paintEvent(self, event):
        from PyQt6.QtGui import QLinearGradient, QPainterPath
        get = self.settings.get
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        frame = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        sky = QLinearGradient(frame.topLeft(), frame.bottomLeft())  # светлый кадр: видно и подложку, и обводку
        sky.setColorAt(0, QColor(120, 170, 220))
        sky.setColorAt(0.7, QColor(235, 215, 170))
        sky.setColorAt(1, QColor(90, 110, 80))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(sky)
        p.drawRoundedRect(frame, 10, 10)

        # Размер — как в video.qml: доля высоты кадра; превью ниже кадра, поэтому крупнее
        size = max(10.0, frame.height() * 0.048 * 2.2 * get("subtitle_scale") / 100)
        font = QFont(self.font())
        font.setPixelSize(round(size))
        font.setWeight(QFont.Weight.Bold if get("subtitle_bold") else QFont.Weight.Medium)
        text = tr("Так будут выглядеть субтитры")
        metrics = QFontMetrics(font)
        width = metrics.horizontalAdvance(text)
        bottom = frame.bottom() - max(8.0, frame.height() * get("subtitle_position") / 100)
        box = QRectF(frame.center().x() - width / 2, bottom - metrics.height(), width, metrics.height())
        opacity = get("subtitle_bg_opacity")
        if opacity > 0:
            pad = QRectF(box).adjusted(-size * 0.45, -size * 0.175, size * 0.45, size * 0.175)
            p.setBrush(QColor(0, 0, 0, round(255 * opacity / 100)))
            p.drawRoundedRect(pad, size * 0.3, size * 0.3)
        color = QColor(get("subtitle_color"))
        baseline = QPointF(box.left(), box.top() + metrics.ascent())
        if get("subtitle_outline") or opacity <= 0:
            path = QPainterPath()
            path.addText(baseline, font, text)
            p.setPen(QPen(QColor("black"), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                          Qt.PenJoinStyle.RoundJoin))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
        p.setFont(font)
        p.setPen(color if color.isValid() else QColor("white"))
        p.drawText(baseline, text)


class Segment(QPushButton):
    """Сегмент переключателя. Ширина — по полужирной надписи, чтобы выбранный
    вариант (он полужирный) не обрезался и сегменты не прыгали при выборе"""

    PADDING = 14

    def sizeHint(self):
        bold = QFont(self.font())
        bold.setWeight(QFont.Weight.DemiBold)
        width = QFontMetrics(bold).horizontalAdvance(self.text()) + 2 * self.PADDING
        return QSize(max(width, 44), 28)

    def minimumSizeHint(self):
        return self.sizeHint()


class CloseButton(QPushButton):
    """Круглая стеклянная кнопка с крестиком, нарисованным точно по центру"""

    def __init__(self):
        super().__init__()
        self.setFixedSize(32, 32)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setObjectName("close")
        GlassLook(self)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(T.color("text" if self.underMouse() else "text_sub"), 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        c = QRectF(self.rect()).center()
        r = 4.5
        p.drawLine(QPointF(c.x() - r, c.y() - r), QPointF(c.x() + r, c.y() + r))
        p.drawLine(QPointF(c.x() - r, c.y() + r), QPointF(c.x() + r, c.y() - r))


class SegmentedControl(QWidget):
    """
    Выбор одного варианта из нескольких — сегменты в стеклянной «капсуле».
    Объёмная подложка выбранного варианта одна на весь переключатель и плавно
    переезжает под выбранный вариант: рисуется здесь же, с дробными координатами,
    и анимируется с частотой кадров монитора — без рывков по целым пикселям.
    """

    changed = pyqtSignal(object)
    SLIDE_MS = 280
    RADIUS = 8

    def __init__(self, options, current):
        super().__init__()
        self.setObjectName("segmented")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)
        self._thumb = None              # QRectF подложки сейчас
        self._from = self._to = None    # откуда и куда она едет
        self._slide = SmoothAnimation(self.SLIDE_MS, self)
        self._slide.step.connect(self._on_slide)

        self._group = QButtonGroup(self)
        self._values = []
        for label, value in options:
            btn = Segment()
            bind(btn, "setText", label)
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn.setObjectName("segment")
            btn.setChecked(value == current)
            btn.installEventFilter(self)  # сменился размер (язык) — подложка следом
            self._group.addButton(btn, len(self._values))
            self._values.append(value)
            layout.addWidget(btn)
        self._group.idClicked.connect(self._on_clicked)

    def _target(self):
        btn = self._group.checkedButton()
        return QRectF(btn.geometry()) if btn else None

    def _on_clicked(self, index: int):
        target = self._target()
        if self._thumb is not None and self.isVisible():
            self._from, self._to = QRectF(self._thumb), target
            self._slide.start()
        else:
            self._snap()
        self.changed.emit(self._values[index])

    def _on_slide(self, t: float):
        a, b = self._from, self._to
        self._thumb = QRectF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t,
                             a.width() + (b.width() - a.width()) * t,
                             a.height() + (b.height() - a.height()) * t)
        self.update()

    def _snap(self):
        if self._slide.is_running():
            self._to = self._target()  # разметка сдвинулась на ходу — едем в новое место
        else:
            self._thumb = self._target()
            self.update()

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Move) and obj is self._group.checkedButton():
            self._snap()
        return False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._snap()

    def paintEvent(self, event):
        # фон «капсулы» — из стилей (WA_StyledBackground), здесь — только подложка
        if self._thumb is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self._thumb.adjusted(0.5, 0.5, -0.5, -0.5)
        paint_glass_shadow(p, rect, self.RADIUS)
        paint_glass(p, rect, self.RADIUS, kind="segment")


class SettingsDialog(QDialog):
    """Стеклянное окно настроек"""

    WIDTH = 600
    HEIGHT = 640           # по умолчанию — дальше прокрутка; размер меняют за края
    MIN_SIZE = (520, 320)
    EDGE = 8               # ширина «ручки» у края окна, за которую тянут
    CORNER = 28            # у края ближе этого к углу — тянется угол (скругление 26)
    history_cleared = pyqtSignal()

    def __init__(self, settings, parent=None, updates=None):
        super().__init__(parent)
        self.settings = settings
        self.updates = updates  # UpdateChecker: кнопка «Проверить»
        self._folder_updates = []  # обновить подписи папок при смене языка
        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMinimumSize(*self.MIN_SIZE)
        self._drag_from = None
        self._resizing = None  # (края, курсор и геометрия при нажатии), пока тянут за край

        self.panel = GlassPanel(self, radius=26, tint_alpha=248)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.panel)

        panel_layout = QVBoxLayout(self.panel)
        panel_layout.setContentsMargins(26, 16, 14, 20)
        panel_layout.setSpacing(6)
        header = self._header()
        header.setContentsMargins(0, 0, 12, 0)
        panel_layout.addLayout(header)

        # Содержимое прокручивается, если не помещается на экран
        content = QWidget()
        content.setObjectName("content")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 12, 0)
        layout.setSpacing(6)
        self._build(layout)
        scroll = QScrollArea()
        scroll.setObjectName("scroll")
        scroll.setWidget(content)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setAutoFillBackground(False)
        panel_layout.addWidget(scroll)
        self.setStyleSheet(self._styles())
        # Тему меняют прямо здесь — перекрашиваемся сразу (MainWindow уже сменил палитру)
        settings.changed.connect(self._on_setting_changed)

        # Размер: запомненный или по умолчанию, но не больше экрана
        screen = (parent or self).screen().availableGeometry()
        natural = content.sizeHint().height() + 90  # всё содержимое без прокрутки
        width = settings.get("settings_width") or self.WIDTH
        height = settings.get("settings_height") or min(self.HEIGHT, natural)
        self.resize(min(width, screen.width() - 40), min(height, screen.height() - 40))
        # Тянуть за края: панель занимает всё окно, поэтому края ловим на ней
        self.panel.setMouseTracking(True)
        self.panel.installEventFilter(self)

    # ----- Построение -----

    def _header(self):
        title = QLabel()
        bind(title, "setText", "Настройки")
        title.setObjectName("title")
        close = CloseButton()
        bind(close, "setToolTip", "Закрыть (Esc)")
        close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addWidget(title)
        row.addStretch()
        row.addWidget(close)
        return row

    def _section(self, layout, name: str):
        label = QLabel()
        bind(label, "setText", name)
        label.setObjectName("section")
        layout.addSpacing(4)
        layout.addWidget(label)
        card = QWidget()
        card.setObjectName("card")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 2, 16, 2)
        card_layout.setSpacing(0)
        layout.addWidget(card)
        return card_layout

    def _row(self, card_layout, text: str, control: QWidget, hint: str = ""):
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 6, 0, 6)
        labels = QVBoxLayout()
        labels.setSpacing(1)
        label = QLabel()
        bind(label, "setText", text)
        label.setObjectName("row_label")
        labels.addWidget(label)
        if isinstance(hint, QLabel):  # подсказка с меняющимся текстом (не bind)
            hint.setObjectName("hint")
            hint.setWordWrap(True)
            labels.addWidget(hint)
        elif hint:
            hint_label = QLabel()
            bind(hint_label, "setText", hint)
            hint_label.setObjectName("hint")
            hint_label.setWordWrap(True)  # длинная подсказка не раздвигает окно
            labels.addWidget(hint_label)
        # Подписи занимают всё место слева от элемента — подсказка не переносится раньше времени
        row_layout.setSpacing(16)
        row_layout.addLayout(labels, 1)
        row_layout.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        card_layout.addWidget(row)
        return row

    def _stacked_row(self, card_layout, text: str, control: QWidget, hint: str = ""):
        """Подпись сверху, элемент управления на всю ширину под ней"""
        row = QWidget()
        row_layout = QVBoxLayout(row)
        row_layout.setContentsMargins(0, 6, 0, 8)
        row_layout.setSpacing(6)
        label = QLabel()
        bind(label, "setText", text)
        label.setObjectName("row_label")
        row_layout.addWidget(label)
        if hint:
            hint_label = QLabel()
            bind(hint_label, "setText", hint)
            hint_label.setObjectName("hint")
            hint_label.setWordWrap(True)  # длинная подсказка не раздвигает окно
            row_layout.addWidget(hint_label)
        row_layout.addWidget(control)
        card_layout.addWidget(row)
        return row

    def _segmented(self, key: str, options):
        control = SegmentedControl(options, self.settings.get(key))
        control.changed.connect(lambda value: self.settings.set(key, value))
        return control

    def _toggle(self, key: str):
        control = ToggleSwitch(self.settings.get(key))
        control.toggled.connect(lambda value: self.settings.set(key, value))
        return control

    def _build(self, layout):
        card = self._section(layout, "Воспроизведение")
        self._row(card, "Продолжать с места остановки", self._segmented(
            "resume", [("Всегда", "always"), ("Спрашивать", "ask"), ("Никогда", "never")]))
        self._row(card, "Шаг перемотки", self._segmented(
            "skip_seconds", [("5 с", 5), ("10 с", 10), ("15 с", 15), ("30 с", 30)]))
        self._row(card, "Когда видео закончилось", self._segmented(
            "on_end", [("Стоп", "stop"), ("Следующее", "next"), ("Повтор", "repeat")]))
        self._row(card, "Следующая серия автоматически", self._toggle("series_autoplay"),
                  "В конце серии сериала — следующая через 5 секунд")
        self._row(card, "Пауза по клику на видео", self._toggle("click_to_pause"),
                  "Двойной клик — полный экран, колесо мыши — громкость")
        self.hotkeys_button = self._pill("Настроить…", self.open_hotkeys)
        self._row(card, "Горячие клавиши", self.hotkeys_button,
                  "Свои клавиши для паузы, перемотки, субтитров и остального")

        card = self._section(layout, "Звук")
        self._row(card, "Запоминать громкость", self._toggle("remember_volume"),
                  "Громкость при следующем запуске будет той же")

        card = self._section(layout, "Оформление")
        self._row(card, "Язык", self._segmented("language", list(LANGUAGES)))
        self._row(card, "Тема", self._segmented("theme", [(label, value) for label, value in THEME_NAMES]),
                  "Светлая и тёмная: цвета видео — только вокруг него")
        self._stacked_row(card, "Формат картинки", self._segmented(
            "aspect_mode", [(label, value) for label, value, _ in ASPECT_MODES]),
            "Как видео вписывается в окно. Переключать на ходу — клавиша A")
        self._row(card, "Фон под цвета видео", self._toggle("ambient_background"),
                  "Цветные пятна фона подстраиваются под картинку")

        card = self._section(layout, "Улучшение картинки")
        sharpness = PercentSlider(self.settings.get("sharpness_level"))
        sharpness.changed.connect(lambda value: self.settings.set("sharpness_level", value))
        self._row(card, "FidelityFX CAS", sharpness, "Резкость без ореолов вокруг краёв")
        self._row(card, "Debanding", self._toggle("deband"),
                  "Сглаживает ступеньки на небе и в тёмных сценах")
        self._row(card, "AMD FSR", self._toggle("fsr"),
                  "Чёткое увеличение видео меньше экрана")
        self._row(card, "Anime4K", self._segmented(
            "anime4k_mode", [("Выкл", "off"), ("Авто", "auto"), ("Всегда", "always")]),
            "Нейросеть для аниме. «Авто» — сама решит")

        card = self._section(layout, "Цвет")
        for key, title in (("color_brightness", "Яркость"), ("color_contrast", "Контраст"),
                           ("color_saturation", "Насыщенность"), ("color_gamma", "Гамма")):
            slider = PercentSlider(self.settings.get(key), -50, 50)
            slider.changed.connect(lambda value, k=key: self.settings.set(k, value))
            self._row(card, title, slider)
        hint = QLabel()
        bind(hint, "setText", "Двойной клик по ползунку — сбросить")
        hint.setObjectName("hint")
        card.addWidget(hint)

        card = self._section(layout, "Субтитры")
        self._row(card, "Файлы рядом с видео", self._toggle("subtitle_autoload"),
                  "«Фильм.srt» рядом с «Фильм.mkv» включится сам")
        self._subtitle_style_rows(card)

        card = self._section(layout, "Полноэкранный режим")
        self._row(card, "Прятать панель и курсор", self._segmented(
            "fullscreen_hide_seconds", [("2 с", 2), ("3 с", 3), ("5 с", 5), ("Никогда", 0)]),
            "Через сколько секунд без движения мыши")

        card = self._section(layout, "Папки")
        self._folder_row(card, "playlist_folder", "Папка-плейлист",
                         "Не выбрана — очередь собирается вручную")
        self._row(card, "Следить за новыми видео", self._toggle("watch_folder"),
                  "Новые файлы из папки сами появятся в очереди")
        self._row(card, "Порядок в очереди", self._segmented(
            "folder_sort", [("По имени", "name"), ("По дате", "date")]))
        self._row(card, "Запоминать очередь", self._toggle("remember_queue"),
                  "Добавленные вручную видео останутся после перезапуска")

        card = self._section(layout, "Система")
        startup = ToggleSwitch(autostart.is_enabled())
        startup.toggled.connect(self._set_autostart)
        startup.setEnabled(autostart.is_supported())
        self._row(card, "Запускать вместе с Windows", startup,
                  "Lucent откроется при входе в систему")
        from core.discord_presence import DiscordPresence
        if DiscordPresence().available:
            self._row(card, "Discord", self._toggle("discord_presence"),
                      "Показывать в профиле, что смотрю: название и серию")

        buttons = QWidget()
        buttons_layout = QHBoxLayout(buttons)
        buttons_layout.setContentsMargins(0, 0, 0, 0)
        buttons_layout.setSpacing(8)
        buttons_layout.addWidget(self._pill("Открыть папку", report.open_log_folder))
        buttons_layout.addWidget(self._pill("Сообщить о проблеме", lambda: report.report_problem()))
        self._row(card, "Журнал ошибок", buttons)
        self._row(card, "Отправлять отчёты о падениях", self._toggle("send_reports"),
                  "Только текст ошибки и версия программы")

        card = self._section(layout, "Обновления")
        if self.updates is not None:
            # Версия, под ней — итог проверки; кнопка всегда «Проверить», как в других программах
            self.update_status = QLabel()
            self._update_state = "idle"
            self._show_update_status()
            self.check_button = self._pill("Проверить обновления", self._check_updates)
            self._row(card, f"Lucent {APP_VERSION}", self.check_button, self.update_status)
            self.updates.finished.connect(self._on_update_checked)

        card = self._section(layout, "История")
        self.clear_button = self._pill("Очистить", self._clear_history)
        self.clear_button.setObjectName("danger")
        self._row(card, "История просмотров", self.clear_button,
                  "Места остановки во всех видео")

    def _on_setting_changed(self, key, _value):
        if key == "language" and self.updates is not None:
            self._show_update_status()
        if key == "language":  # bind-надписи уже переведены MainWindow; остались папки
            for refresh in self._folder_updates:
                refresh()
            for slider in self.findChildren(PercentSlider):
                slider.retranslate()
        if key == "theme":
            self.setStyleSheet(self._styles())
            GlassLook.retheme_all()
            for widget in self.findChildren(QWidget):
                widget.update()
            self.update()

    def open_hotkeys(self):
        from ui.hotkeys_dialog import HotkeysDialog
        dialog = HotkeysDialog(self.settings, self)
        dialog.exec()

    def _subtitle_style_rows(self, card):
        """Вид субтитров: размер, цвет, жирный, подложка, обводка, высота — и сброс всего этого"""
        defaults = self.settings.DEFAULTS
        preview = SubtitlePreview(self.settings)
        preview_row = QWidget()
        preview_layout = QVBoxLayout(preview_row)
        preview_layout.setContentsMargins(0, 8, 0, 6)
        preview_layout.addWidget(preview)
        card.addWidget(preview_row)
        self.subtitle_preview = preview

        def slider(key, minimum, maximum, zero_off=False):
            control = PercentSlider(self.settings.get(key), minimum, maximum, defaults[key], zero_off)
            control.changed.connect(lambda value: self.settings.set(key, value))
            return control

        self.subtitle_controls = {
            "subtitle_scale": slider("subtitle_scale", 50, 200),
            "subtitle_color": ColorSwatches(SUBTITLE_COLORS, self.settings.get("subtitle_color")),
            "subtitle_bold": self._toggle("subtitle_bold"),
            "subtitle_bg_opacity": slider("subtitle_bg_opacity", 0, 100, zero_off=True),
            "subtitle_outline": self._toggle("subtitle_outline"),
            "subtitle_position": slider("subtitle_position", 0, 30),
        }
        self.subtitle_controls["subtitle_color"].changed.connect(
            lambda value: self.settings.set("subtitle_color", value))
        self._row(card, "Размер текста", self.subtitle_controls["subtitle_scale"])
        self._row(card, "Цвет букв", self.subtitle_controls["subtitle_color"])
        self._row(card, "Жирный шрифт", self.subtitle_controls["subtitle_bold"])
        self._row(card, "Подложка под текстом", self.subtitle_controls["subtitle_bg_opacity"],
                  "Непрозрачность тёмного фона. «Выкл» — текст с чёрной обводкой")
        self._row(card, "Обводка букв", self.subtitle_controls["subtitle_outline"],
                  "Чёрный контур — читается на светлом кадре")
        self._row(card, "Высота над краем кадра", self.subtitle_controls["subtitle_position"])
        reset = self._pill("Сбросить вид субтитров", self._reset_subtitle_style)
        self._row(card, "По умолчанию", reset,
                  "Размер, цвет, подложка, обводка и высота — как после установки. "
                  "У .ass-файлов своё оформление")

    def _reset_subtitle_style(self):
        defaults = self.settings.DEFAULTS
        for key, control in self.subtitle_controls.items():
            if isinstance(control, ToggleSwitch):
                control.setChecked(defaults[key])
            else:
                control.set_value(defaults[key])
        self.settings.reset(SUBTITLE_STYLE_KEYS)  # на случай, если виджет уже стоял на этом значении

    def _pill(self, text: str, slot):
        btn = QPushButton()
        bind(btn, "setText", text)
        btn.setObjectName("pill")
        btn.setFixedHeight(30)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        btn.clicked.connect(slot)
        GlassLook(btn)
        return btn

    # ----- Действия -----

    def _folder_row(self, card, key: str, title: str, empty_text: str):
        """Строка «папка»: путь под названием, кнопки «Сбросить» и «Выбрать…»"""
        hint = QLabel()
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        buttons = QWidget()
        buttons_layout = QHBoxLayout(buttons)
        buttons_layout.setContentsMargins(0, 0, 0, 0)
        buttons_layout.setSpacing(6)
        reset = self._pill("Сбросить", lambda: update(""))
        choose = self._pill("Выбрать…", lambda: pick())
        buttons_layout.addWidget(reset)
        buttons_layout.addWidget(choose)
        row = self._row(card, title, buttons)
        row.layout().itemAt(0).layout().addWidget(hint)

        def update(folder: str):
            self.settings.set(key, folder)
            if folder:
                # В окне выбора папки Windows файлов не показывает — говорим, что нашлось
                videos, _ = find_videos(folder, VIDEO_EXTENSIONS)
                found = tr("Видео, включая подпапки: {}").format(len(videos)) if videos else tr("В этой папке нет видео")
                hint.setText((folder if len(folder) <= 46 else "…" + folder[-45:]) + "\n" + found)
            else:
                hint.setText(tr(empty_text))
            hint.setToolTip(folder)
            reset.setVisible(bool(folder))

        def pick():
            start = self.settings.get(key) or str(Path.home())
            folder = QFileDialog.getExistingDirectory(self, tr(title), start)
            if folder:
                update(folder)

        update(self.settings.get(key))
        self._folder_updates.append(lambda: update(self.settings.get(key)))

    def _set_autostart(self, enabled: bool):
        try:
            autostart.set_enabled(enabled)
        except OSError as e:
            QMessageBox.warning(self, "Lucent", tr("Не удалось изменить автозапуск:\n{}").format(e))

    def _check_updates(self):
        self.check_button.setEnabled(False)
        self._update_state = "checking"
        self._show_update_status()
        self.updates.check(manual=True)

    def _on_update_checked(self, status: str):
        self.check_button.setEnabled(True)
        self._update_state = status
        self._show_update_status()

    def _show_update_status(self):
        """Итог проверки под версией; до проверки — когда проверяли в последний раз"""
        state = self._update_state
        if state == "checking":
            text = tr("Проверяю…")
        elif state == "latest":
            text = tr("Установлена последняя версия")
        elif state in ("available", "skipped"):
            text = tr("Доступна версия {}").format(self.updates.latest_version)
        elif state == "error":
            text = tr("Не удалось проверить: нет соединения")
        else:
            checked = self.settings.get("last_update_check")
            if not checked:
                text = tr("Ещё не проверялось")
            else:
                when = QDateTime.fromSecsSinceEpoch(checked)
                if when.date() == QDate.currentDate():
                    text = tr("Проверено: сегодня в {}").format(when.toString("HH:mm"))
                else:
                    text = tr("Проверено: {}").format(when.toString("dd.MM.yyyy"))
        self.update_status.setText(text)

    def _clear_history(self):
        answer = QMessageBox.question(
            self, "Lucent", tr("Очистить историю просмотров?\nМеста остановки во всех видео забудутся.")
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.history_cleared.emit()
            bind(self.clear_button, "setText", "Очищено")
            self.clear_button.setEnabled(False)

    # ----- Размер: тянуть за края и углы -----

    def _edges_at(self, pos) -> Qt.Edge:
        """Какие края окна под курсором (pos — в координатах окна)"""
        edges = Qt.Edge(0)
        if pos.x() < self.EDGE:
            edges |= Qt.Edge.LeftEdge
        elif pos.x() >= self.width() - self.EDGE:
            edges |= Qt.Edge.RightEdge
        if pos.y() < self.EDGE:
            edges |= Qt.Edge.TopEdge
        elif pos.y() >= self.height() - self.EDGE:
            edges |= Qt.Edge.BottomEdge
        # Углы скруглены и в самом углу прозрачны (мышь проходит насквозь) — угол тянут
        # у края в пределах скругления
        corner = self.CORNER
        if edges & (Qt.Edge.LeftEdge | Qt.Edge.RightEdge):
            if pos.y() < corner:
                edges |= Qt.Edge.TopEdge
            elif pos.y() >= self.height() - corner:
                edges |= Qt.Edge.BottomEdge
        if edges & (Qt.Edge.TopEdge | Qt.Edge.BottomEdge):
            if pos.x() < corner:
                edges |= Qt.Edge.LeftEdge
            elif pos.x() >= self.width() - corner:
                edges |= Qt.Edge.RightEdge
        return edges

    _CURSORS = {
        Qt.Edge.LeftEdge: Qt.CursorShape.SizeHorCursor, Qt.Edge.RightEdge: Qt.CursorShape.SizeHorCursor,
        Qt.Edge.TopEdge: Qt.CursorShape.SizeVerCursor, Qt.Edge.BottomEdge: Qt.CursorShape.SizeVerCursor,
        Qt.Edge.LeftEdge | Qt.Edge.TopEdge: Qt.CursorShape.SizeFDiagCursor,
        Qt.Edge.RightEdge | Qt.Edge.BottomEdge: Qt.CursorShape.SizeFDiagCursor,
        Qt.Edge.RightEdge | Qt.Edge.TopEdge: Qt.CursorShape.SizeBDiagCursor,
        Qt.Edge.LeftEdge | Qt.Edge.BottomEdge: Qt.CursorShape.SizeBDiagCursor,
    }

    def eventFilter(self, obj, event):
        # startSystemResize у окна без системной рамки Windows не выполняет — тянем сами
        kind = event.type()
        if obj is self.panel and kind in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress,
                                          QEvent.Type.MouseButtonRelease):
            if kind == QEvent.Type.MouseMove and self._resizing is not None:
                self._resize_to(event.globalPosition().toPoint())
                return True
            if kind == QEvent.Type.MouseButtonRelease and self._resizing is not None:
                self._resizing = None
                return True
            edges = self._edges_at(self.panel.mapTo(self, event.position().toPoint()))
            if kind == QEvent.Type.MouseMove and not event.buttons():
                if edges:
                    self.panel.setCursor(self._CURSORS[edges])
                else:
                    self.panel.unsetCursor()
            elif kind == QEvent.Type.MouseButtonPress and edges and event.button() == Qt.MouseButton.LeftButton:
                self._resizing = (edges, event.globalPosition().toPoint(), self.geometry())
                return True
        return super().eventFilter(obj, event)

    def _resize_to(self, cursor):
        edges, start, geo = self._resizing
        dx, dy = cursor.x() - start.x(), cursor.y() - start.y()
        min_w, min_h = self.MIN_SIZE
        left, top, right, bottom = geo.left(), geo.top(), geo.right(), geo.bottom()
        if edges & Qt.Edge.LeftEdge:
            left = min(left + dx, right - min_w + 1)
        if edges & Qt.Edge.RightEdge:
            right = max(right + dx, left + min_w - 1)
        if edges & Qt.Edge.TopEdge:
            top = min(top + dy, bottom - min_h + 1)
        if edges & Qt.Edge.BottomEdge:
            bottom = max(bottom + dy, top + min_h - 1)
        self.setGeometry(QRect(QPoint(left, top), QPoint(right, bottom)))

    def done(self, result):
        self.settings.set("settings_width", self.width())
        self.settings.set("settings_height", self.height())
        super().done(result)

    # ----- Перетаскивание окна за любое пустое место -----

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_from = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_from is not None:
            self.move(event.globalPosition().toPoint() - self._drag_from)

    def mouseReleaseEvent(self, event):
        self._drag_from = None

    # ----- Стили -----

    def _styles(self) -> str:
        return f"""
            QLabel#title {{ color: {T.text}; font-size: 22px; font-weight: 700; }}
            QLabel#section {{
                color: {T.text_sub}; font-size: 12px; font-weight: 600; padding-left: 6px;
            }}
            QScrollArea#scroll, QWidget#content {{ background: transparent; border: none; }}
            QWidget#card {{ background-color: {T.card}; border-radius: 16px; }}
            QLabel#row_label {{ color: {T.text}; font-size: 13px; }}
            QLabel#hint {{ color: {T.text_sub}; font-size: 12px; }}
            QLabel#slider_value {{ color: {T.text_sub}; font-size: 13px; }}
            QWidget#segmented {{ background-color: {T.segmented}; border-radius: 10px; }}
            QPushButton#segment {{
                background: transparent; color: {T.text_sub}; border: none;
                padding: 0; font-size: 12px;
            }}
            QPushButton#segment:hover {{ color: {T.text}; }}
            QPushButton#segment:checked {{ color: {T.text}; font-weight: 600; }}
            /* подложку выбранного сегмента рисует SegmentedControl, она переезжает анимацией */
            /* Объём, блик и тень кнопок рисует GlassLook (ui/glass_button.py) */
            QPushButton#pill, QPushButton#danger, QPushButton#pill:hover, QPushButton#danger:hover,
            QPushButton#pill:pressed, QPushButton#danger:pressed {{
                background: transparent; color: {T.text}; border: none;
                padding: 0 16px; font-size: 12px; font-weight: 600;
            }}
            QPushButton#danger, QPushButton#danger:hover, QPushButton#danger:pressed {{ color: {T.danger}; }}
            QPushButton#danger:disabled {{ color: {T.text_muted}; }}
            QPushButton#close, QPushButton#close:hover, QPushButton#close:pressed {{
                background: transparent; border: none;
            }}
        """
