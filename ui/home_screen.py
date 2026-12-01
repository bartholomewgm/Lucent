"""
Экран «Продолжить просмотр»: когда ничего не играет, вместо пустой области видео —
карточки недосмотренных видео (обложка, название, сколько осталось). Клик —
продолжить с места остановки; правый клик — убрать из списка.
"""

from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QFontMetrics, QPainter, QPainterPath
from PyQt6.QtWidgets import QGridLayout, QLabel, QVBoxLayout, QWidget

from core.i18n import bind, tr
from core.media_formats import display_name, is_url
from ui.controls import format_time
from ui.glass import make_glass_menu
from ui.icons import Icons, draw_icon
from ui.styles import FONT_NAME, T


def time_left_text(position: int, duration: int) -> str:
    """«Осталось 12 мин» / «Осталось 1 ч 5 мин»; длительность неизвестна — где остановились"""
    if duration <= 0:
        return tr("Остановились на {}").format(format_time(position))
    minutes = max(1, round((duration - position) / 60000))
    if minutes >= 60:
        return tr("Осталось {} ч {} мин").format(minutes // 60, minutes % 60)
    return tr("Осталось {} мин").format(minutes)


class VideoCard(QWidget):
    """Карточка: обложка 16:9 со скруглением, полоска прогресса, название и сколько осталось"""

    clicked = pyqtSignal(str)
    forget_requested = pyqtSignal(str)
    TEXT_HEIGHT = 50
    RADIUS = 14

    def __init__(self, path: str, position: int, duration: int):
        super().__init__()
        self.path, self.position, self.duration = path, position, duration
        self.image = None
        self._hover = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(path)
        self.setMouseTracking(True)

    def heightForWidth(self, width: int) -> int:
        return round(width * 9 / 16) + self.TEXT_HEIGHT

    def hasHeightForWidth(self) -> bool:
        return True

    def set_image(self, image):
        self.image = image
        self.update()

    def enterEvent(self, event):
        self._hover = True
        self.update()

    def leaveEvent(self, event):
        self._hover = False
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.path)

    def contextMenuEvent(self, event):
        menu = make_glass_menu(self)
        menu.addAction(tr("Убрать из списка")).triggered.connect(lambda: self.forget_requested.emit(self.path))
        menu.exec(event.globalPos())

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w = self.width()
        thumb = QRectF(0, 0, w, round(w * 9 / 16))
        clip = QPainterPath()
        clip.addRoundedRect(thumb, self.RADIUS, self.RADIUS)
        p.save()
        p.setClipPath(clip)
        p.fillRect(thumb, T.color("placeholder"))
        if self.image is not None and not self.image.isNull():
            # По центру, с обрезкой до 16:9
            img = self.image
            scale = max(thumb.width() / img.width(), thumb.height() / img.height())
            sw, sh = thumb.width() / scale, thumb.height() / scale
            p.drawImage(thumb, img, QRectF((img.width() - sw) / 2, (img.height() - sh) / 2, sw, sh))
        else:
            size = min(thumb.height() * 0.3, 48)
            draw_icon(p, Icons.LINK if is_url(self.path) else Icons.VIDEO,
                      QRectF(thumb.center().x() - size / 2, thumb.center().y() - size / 2, size, size),
                      T.color("text_muted"))
        if self._hover:
            p.fillRect(thumb, T.color("fill_hover"))
            size = min(thumb.height() * 0.32, 52)
            draw_icon(p, Icons.PLAY, QRectF(thumb.center().x() - size / 2, thumb.center().y() - size / 2, size, size),
                      T.color("text"))
        # Полоска: сколько уже посмотрели
        if self.duration > 0:
            bar = QRectF(0, thumb.bottom() - 4, w, 4)
            p.fillRect(bar, T.color("groove"))
            p.fillRect(QRectF(0, bar.top(), w * min(1.0, self.position / self.duration), 4), T.color("accent"))
        p.restore()
        p.setPen(T.color("outline"))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(thumb.adjusted(0.5, 0.5, -0.5, -0.5), self.RADIUS, self.RADIUS)

        title_font = QFont(FONT_NAME)
        title_font.setPixelSize(14)
        title_font.setWeight(QFont.Weight.DemiBold)
        p.setFont(title_font)
        p.setPen(T.color("text"))
        title = QFontMetrics(title_font).elidedText(display_name(self.path), Qt.TextElideMode.ElideRight, w - 4)
        p.drawText(QRectF(2, thumb.bottom() + 8, w - 4, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
        small = QFont(FONT_NAME)
        small.setPixelSize(12)
        p.setFont(small)
        p.setPen(T.color("text_sub"))
        p.drawText(QRectF(2, thumb.bottom() + 28, w - 4, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   time_left_text(self.position, self.duration))


class HomeScreen(QWidget):
    """Сетка карточек: колонок столько, сколько влезает, не больше двух рядов"""

    open_requested = pyqtSignal(str)
    forget_requested = pyqtSignal(str)
    thumbnail_wanted = pyqtSignal(str)  # обложку снимает Thumbnailer главного окна
    MIN_CARD = 200
    MAX_CARD = 300
    SPACING = 18
    MAX_ROWS = 2

    def __init__(self):
        super().__init__()
        self._items = []   # [(путь, место, длительность)]
        self._cards = []
        self._images = {}  # путь → обложка (снимаются по одной)
        self._pending = []
        self.title = QLabel()
        bind(self.title, "setText", "Продолжить просмотр")
        self.grid = QGridLayout()
        self.grid.setSpacing(self.SPACING)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(16)
        layout.addWidget(self.title)
        layout.addLayout(self.grid)
        layout.addStretch()
        self.apply_theme()

    def apply_theme(self):
        self.title.setStyleSheet(f"color: {T.text}; font-size: 20px; font-weight: 700; background: transparent;")
        for card in self._cards:
            card.update()

    def has_items(self) -> bool:
        return bool(self._items)

    def set_items(self, items):
        """Новый список; карточки — по ширине, обложки — по очереди"""
        self._items = list(items)
        self._pending = [path for path, _, _ in self._items if not is_url(path) and path not in self._images]
        self._rebuild()
        self._request_next()

    def _columns(self) -> int:
        available = self.width() - 56
        return max(1, min(len(self._items), (available + self.SPACING) // (self.MIN_CARD + self.SPACING)))

    def _rebuild(self):
        for card in self._cards:
            card.deleteLater()
        self._cards = []
        columns = self._columns()
        available = self.width() - 56
        card_width = min(self.MAX_CARD, (available - self.SPACING * (columns - 1)) // columns)
        for i, (path, position, duration) in enumerate(self._items[:columns * self.MAX_ROWS]):
            card = VideoCard(path, position, duration)
            card.setFixedSize(card_width, card.heightForWidth(card_width))
            card.set_image(self._images.get(path))
            card.clicked.connect(self.open_requested)
            card.forget_requested.connect(self.forget_requested)
            self.grid.addWidget(card, i // columns, i % columns)
            self._cards.append(card)
        self._built_for = (self.width(), len(self._items))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._items and getattr(self, "_built_for", None) != (self.width(), len(self._items)):
            self._rebuild()

    def _request_next(self):
        while self._pending:
            path = self._pending[0]
            if path in self._images:
                self._pending.pop(0)
                continue
            self.thumbnail_wanted.emit(path)
            return

    def on_thumbnail_failed(self, path: str):
        if self._pending and self._pending[0] == path:
            self._pending.pop(0)
            self._request_next()

    def on_thumbnail(self, path: str, image):
        """Обложка готова (сигнал Thumbnailer): показать и попросить следующую"""
        if path not in [p for p, _, _ in self._items]:
            return
        self._images[path] = image
        for card in self._cards:
            if card.path == path:
                card.set_image(image)
        if self._pending and self._pending[0] == path:
            self._pending.pop(0)
        self._request_next()
