"""
Значки интерфейса — векторные фигуры, нарисованные в самом приложении.

Шрифтами значков пользоваться нельзя: Segoe Fluent Icons есть не на всех Windows,
а вшивать его лицензия не разрешает. Без него Windows подставляет случайные символы
(например, иероглифы). Здесь значки не зависят от системы и одинаковы везде.
Все фигуры заданы в квадрате 24×24.
"""

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QTransform
from PyQt6.QtWidgets import QPushButton

from ui.styles import T


class Icons:
    PLAY = "play"
    PAUSE = "pause"
    PREVIOUS = "previous"
    NEXT = "next"
    VOLUME = "volume"
    MUTE = "mute"
    FULLSCREEN = "fullscreen"
    EXIT_FULLSCREEN = "exit_fullscreen"
    ADD = "add"
    VIDEO = "video"
    SETTINGS = "settings"
    CIRCLE_ARROW = "circle_arrow"  # круговая стрелка по часовой
    MINI_PLAYER = "mini_player"
    EXPAND = "expand"  # стрелка выходит из окна: вернуть в большое окно
    SUBTITLES = "subtitles"
    AUDIO_TRACKS = "audio_tracks"  # наушники: выбор звуковой дорожки
    SNAPSHOT = "snapshot"          # фотоаппарат: снимок кадра
    LINK = "link"                  # звенья цепи: открыть ссылку
    SHUFFLE = "shuffle"
    MORE = "more"                  # три точки: меню «Ещё»
    MINIMIZE = "minimize"
    MAXIMIZE = "maximize"
    RESTORE = "restore"
    CLOSE = "close"


def _polygon(*points) -> QPainterPath:
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(*point)
    path.closeSubpath()
    return path


def _lines(*segments) -> QPainterPath:
    """Ломаные линии: каждая — список точек"""
    path = QPainterPath()
    for points in segments:
        path.moveTo(*points[0])
        for point in points[1:]:
            path.lineTo(*point)
    return path


def _speaker() -> QPainterPath:
    return _polygon((3.5, 9.2), (7.2, 9.2), (12, 5), (12, 19), (7.2, 14.8), (3.5, 14.8))


def _gear() -> QPainterPath:
    teeth, outer, inner = 8, 10.4, 7.9
    step = 2 * math.pi / teeth
    points = []
    for i in range(teeth):
        a = i * step
        for angle, radius in ((a - step * 0.30, inner), (a - step * 0.16, outer),
                              (a + step * 0.16, outer), (a + step * 0.30, inner)):
            points.append((12 + radius * math.cos(angle), 12 + radius * math.sin(angle)))
    path = _polygon(*points)
    path.addEllipse(QPointF(12, 12), 3.2, 3.2)
    return path


def _circle_arrow() -> QPainterPath:
    box = QRectF(3, 3, 18, 18)
    path = QPainterPath()
    path.arcMoveTo(box, 45)
    path.arcTo(box, 45, -315)  # по часовой, от правого верхнего края до верха
    path.moveTo(10.2, 0.2)
    path.lineTo(13.4, 3)
    path.lineTo(10.2, 5.8)
    return path


def _video() -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(QRectF(2.5, 5.5, 13.5, 13), 3, 3)
    path.addPath(_polygon((16, 10.5), (21.5, 7.2), (21.5, 16.8), (16, 13.5)))
    return path


def _restore() -> QPainterPath:
    path = QPainterPath()
    path.addRect(QRectF(3, 7, 14, 14))
    path.addPath(_lines([(7, 7), (7, 3), (21, 3), (21, 17), (17, 17)]))
    return path


def _mini_player() -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(QRectF(2.5, 4.5, 19, 15), 2.5, 2.5)
    path.addRoundedRect(QRectF(12, 12, 6.5, 4.5), 1, 1)
    return path


def _subtitles() -> QPainterPath:
    """Экран с двумя строками текста внизу"""
    path = QPainterPath()
    path.addRoundedRect(QRectF(2.5, 4.5, 19, 15), 3, 3)
    path.addPath(_lines([(6.5, 12.5), (10, 12.5)], [(12.5, 12.5), (17.5, 12.5)],
                        [(6.5, 15.8), (14, 15.8)], [(16.5, 15.8), (17.5, 15.8)]))
    return path


def _headphones() -> QPainterPath:
    path = QPainterPath()
    path.arcMoveTo(QRectF(4, 4, 16, 17), 180)
    path.arcTo(QRectF(4, 4, 16, 17), 180, -180)
    path.addRoundedRect(QRectF(3.5, 13, 4.5, 7), 1.6, 1.6)
    path.addRoundedRect(QRectF(16, 13, 4.5, 7), 1.6, 1.6)
    return path


def _snapshot() -> QPainterPath:
    path = QPainterPath()
    path.moveTo(2.5, 9)
    path.lineTo(2.5, 18)
    path.quadTo(2.5, 19.5, 4, 19.5)
    path.lineTo(20, 19.5)
    path.quadTo(21.5, 19.5, 21.5, 18)
    path.lineTo(21.5, 9)
    path.quadTo(21.5, 7.5, 20, 7.5)
    path.lineTo(16.5, 7.5)
    path.lineTo(15, 5)
    path.lineTo(9, 5)
    path.lineTo(7.5, 7.5)
    path.lineTo(4, 7.5)
    path.quadTo(2.5, 7.5, 2.5, 9)
    path.addEllipse(QPointF(12, 13.2), 3.6, 3.6)
    return path


def _link() -> QPainterPath:
    """Два звена цепи наискосок"""
    path = QPainterPath()
    path.addRoundedRect(QRectF(2.5, 9, 11, 6), 3, 3)
    path.addRoundedRect(QRectF(10.5, 9, 11, 6), 3, 3)
    return QTransform().translate(12, 12).rotate(-45).translate(-12, -12).map(path)


def _shuffle() -> QPainterPath:
    return _lines([(3, 7), (7, 7), (15, 17), (20, 17)], [(3, 17), (7, 17), (9.5, 13.9)],
                  [(12.5, 10.1), (15, 7), (20, 7)],
                  [(17.5, 4.5), (20, 7), (17.5, 9.5)], [(17.5, 14.5), (20, 17), (17.5, 19.5)])


def _more() -> QPainterPath:
    path = QPainterPath()
    for x in (5.5, 12, 18.5):
        path.addEllipse(QPointF(x, 12), 1.9, 1.9)
    return path


def _rect_path(rect: QRectF) -> QPainterPath:
    path = QPainterPath()
    path.addRect(rect)
    return path


def _pause() -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(QRectF(6, 4, 4.4, 16), 1.4, 1.4)
    path.addRoundedRect(QRectF(13.6, 4, 4.4, 16), 1.4, 1.4)
    return path


def _prev_next(flip: bool) -> QPainterPath:
    path = _polygon((6, 5.5), (17, 12), (6, 18.5))
    path.addRoundedRect(QRectF(17.2, 4.5, 2.6, 15), 1.2, 1.2)
    return QTransform(-1, 0, 0, 1, 24, 0).map(path) if flip else path


# Залитые фигуры: сглаженные углы даёт обводка того же цвета
_FILLED = {
    Icons.PLAY: lambda: _polygon((7.5, 4.8), (19.5, 12), (7.5, 19.2)),
    Icons.PAUSE: _pause,
    Icons.PREVIOUS: lambda: _prev_next(True),
    Icons.NEXT: lambda: _prev_next(False),
    Icons.MORE: _more,
}
# Контурные фигуры
_OUTLINED = {
    Icons.FULLSCREEN: lambda: _lines([(4, 9), (4, 4), (9, 4)], [(15, 4), (20, 4), (20, 9)],
                                     [(20, 15), (20, 20), (15, 20)], [(9, 20), (4, 20), (4, 15)]),
    Icons.EXIT_FULLSCREEN: lambda: _lines([(9, 4), (9, 9), (4, 9)], [(20, 9), (15, 9), (15, 4)],
                                          [(15, 20), (15, 15), (20, 15)], [(4, 15), (9, 15), (9, 20)]),
    Icons.ADD: lambda: _lines([(12, 4), (12, 20)], [(4, 12), (20, 12)]),
    Icons.VIDEO: _video,
    Icons.SETTINGS: _gear,
    Icons.CIRCLE_ARROW: _circle_arrow,
    Icons.MINI_PLAYER: _mini_player,
    Icons.SUBTITLES: _subtitles,
    Icons.AUDIO_TRACKS: _headphones,
    Icons.SNAPSHOT: _snapshot,
    Icons.LINK: _link,
    Icons.SHUFFLE: _shuffle,
    Icons.EXPAND: lambda: _lines([(11, 4), (6.5, 4), (4, 6.5), (4, 17.5), (6.5, 20), (17.5, 20), (20, 17.5), (20, 13)],
                                 [(12, 12), (20, 4)], [(14.5, 4), (20, 4), (20, 9.5)]),
    Icons.MINIMIZE: lambda: _lines([(3, 12), (21, 12)]),
    Icons.MAXIMIZE: lambda: _rect_path(QRectF(3, 3, 18, 18)),
    Icons.RESTORE: _restore,
    Icons.CLOSE: lambda: _lines([(3, 3), (21, 21)], [(21, 3), (3, 21)]),
}


def _volume_waves(p: QPainter):
    for radius, span in ((4.6, 70), (8.0, 80)):
        box = QRectF(12 - radius + 1.5, 12 - radius, radius * 2, radius * 2)
        path = QPainterPath()
        path.arcMoveTo(box, span / 2)
        path.arcTo(box, span / 2, -span)
        p.drawPath(path)


def draw_icon(p: QPainter, name: str, rect: QRectF, color: QColor, stroke: float = 1.8):
    """Нарисовать значок в квадрате rect. stroke — толщина линий в единицах сетки 24×24"""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(rect.topLeft())
    p.scale(rect.width() / 24, rect.height() / 24)
    pen = QPen(color, stroke)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)

    if name in _FILLED:
        p.setBrush(color)
        p.drawPath(_FILLED[name]())
    elif name in (Icons.VOLUME, Icons.MUTE):
        p.setBrush(color)
        p.drawPath(_speaker())
        p.setBrush(Qt.BrushStyle.NoBrush)
        if name == Icons.VOLUME:
            _volume_waves(p)
        else:
            p.drawPath(_lines([(15.5, 9), (21, 15)], [(21, 9), (15.5, 15)]))
    else:
        p.drawPath(_OUTLINED[name]())
    p.restore()


# Play ↔ пауза: треугольник — это две половинки, они перетекают в две полоски
_PLAY_HALVES = (((7.5, 4.8), (13.5, 8.4), (13.5, 15.6), (7.5, 19.2)),
                ((13.5, 8.4), (19.5, 12.0), (19.5, 12.0), (13.5, 15.6)))
_PAUSE_HALVES = (((6.0, 4.0), (10.4, 4.0), (10.4, 20.0), (6.0, 20.0)),
                 ((13.6, 4.0), (18.0, 4.0), (18.0, 20.0), (13.6, 20.0)))


def draw_play_pause(p: QPainter, rect: QRectF, color: QColor, t: float):
    """Промежуточный значок: t = 0 — Play, t = 1 — пауза"""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(rect.topLeft())
    p.scale(rect.width() / 24, rect.height() / 24)
    pen = QPen(color, 1.8)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(color)
    for play, pause in zip(_PLAY_HALVES, _PAUSE_HALVES):
        points = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for a, b in zip(play, pause)]
        p.drawPath(_polygon(*points))
    p.restore()


class IconButton(QPushButton):
    """Кнопка со значком. Фон и объём — как у обычной кнопки (стили, GlassLook).
    Нажатая — значок чуть меньше: кнопка «проминается»"""

    MORPH_MS = 220
    PRESSED_SCALE = 0.88

    def __init__(self, icon: str, icon_size: int = 16, palette=None,
                 color: str = "text", hover_color=None, stroke: float = 1.8):
        super().__init__()
        self.icon_name = icon
        self.icon_size_px = icon_size
        self._palette = palette      # None — текущая тема
        self._color = color          # ключ цвета палитры
        self._hover_color = hover_color  # ключ палитры или QColor
        self._stroke = stroke
        self._morph = None           # (откуда, куда) — идёт перетекание Play ↔ пауза
        self._morph_t = 0.0
        self._morph_anim = None

    def set_icon(self, icon: str):
        if icon == self.icon_name:
            return
        if {icon, self.icon_name} == {Icons.PLAY, Icons.PAUSE} and self.isVisible():
            from ui.anim import SmoothAnimation
            if self._morph_anim is None:
                self._morph_anim = SmoothAnimation(self.MORPH_MS, self)
                self._morph_anim.step.connect(self._on_morph)
            self._morph = (self.icon_name, icon)
            self._morph_t = 0.0
            self._morph_anim.start()
        self.icon_name = icon
        self.update()

    def _on_morph(self, t: float):
        self._morph_t = t
        if t >= 1.0:
            self._morph = None
        self.update()

    def _current_color(self) -> QColor:
        pal = self._palette or T
        wanted = self._hover_color if self._hover_color is not None and self.underMouse() else self._color
        return QColor(wanted) if isinstance(wanted, QColor) else pal.color(wanted)

    def paintEvent(self, event):
        super().paintEvent(event)
        size = self.icon_size_px * (self.PRESSED_SCALE if self.isDown() else 1.0)
        rect = QRectF((self.width() - size) / 2, (self.height() - size) / 2, size, size)
        p = QPainter(self)
        if self._morph:
            start, _end = self._morph
            t = self._morph_t if start == Icons.PLAY else 1.0 - self._morph_t
            draw_play_pause(p, rect, self._current_color(), t)
        else:
            draw_icon(p, self.icon_name, rect, self._current_color(), self._stroke)
