"""
Превью над полосой перемотки: кадр и время в том месте, куда наведена мышь,
как на YouTube. Кадры снимает отдельный скрытый плеер без звука (основной не
трогается); пока мышь движется, запросы прореживаются, чтобы не грузить декодер.
"""

from PyQt6.QtCore import QObject, QRectF, Qt, QTimer, QUrl, pyqtSlot
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath
from PyQt6.QtMultimedia import QMediaPlayer, QVideoFrame, QVideoSink
from PyQt6.QtWidgets import QWidget

from ui.controls import format_time
from ui.styles import FONT_NAME, tabular_digits


class _FrameReceiver(QObject):
    """Кадры приходят из потока декодера: метод QObject — Qt доставит в главный поток"""

    def __init__(self, preview):
        super().__init__(preview)
        self._preview = preview

    @pyqtSlot(QVideoFrame)
    def on_frame(self, frame):
        self._preview._on_frame(frame)


class SeekPreview(QWidget):
    WIDTH = 200          # ширина кадра
    PAD = 6
    TIME_HEIGHT = 26
    GAP = 10             # над полосой
    THROTTLE_MS = 90     # не чаще одного перехода за столько мс

    def __init__(self):
        super().__init__(None, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._source = None   # файл, для которого показываем кадры (None — только время)
        self._loaded = False
        self._image = None
        self._aspect = 16 / 9
        self._time = ""
        self._target = -1

        self._player = QMediaPlayer(self)  # без QAudioOutput — звука нет
        self._sink = QVideoSink(self)
        self._player.setVideoSink(self._sink)
        self._player.mediaStatusChanged.connect(self._on_status)
        self._receiver = _FrameReceiver(self)
        self._sink.videoFrameChanged.connect(self._receiver.on_frame)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(self.THROTTLE_MS)
        self._timer.timeout.connect(self._seek)

    # ----- источник -----

    def set_source(self, path):
        """Видео для превью; None — только время (ссылки, нет видео). Загружается при первом наведении"""
        if path == self._source:
            return
        self._source = path
        self._loaded = False
        self._image = None
        self._player.stop()
        self._player.setSource(QUrl())

    def _on_status(self, status):
        if status in (QMediaPlayer.MediaStatus.LoadedMedia, QMediaPlayer.MediaStatus.BufferedMedia):
            if not self._loaded:
                self._loaded = True
                self._seek()

    # ----- показ -----

    def show_at(self, position_ms: int, global_x: int, slider):
        self._time = format_time(position_ms)
        self._target = position_ms
        if self._source:
            if self._player.source().isEmpty():
                self._player.setSource(QUrl.fromLocalFile(self._source))
            if not self._timer.isActive():
                self._timer.start()
        self._place(global_x, slider)
        self.update()
        if not self.isVisible():
            self.show()

    def hide_preview(self):
        self._timer.stop()
        self.hide()

    def _place(self, global_x: int, slider):
        frame_h = round(self.WIDTH / self._aspect) if self._source else 0
        w = self.WIDTH + 2 * self.PAD if self._source else 72
        h = frame_h + self.TIME_HEIGHT + (2 * self.PAD if self._source else 0)
        self.resize(w, h)
        top = slider.mapToGlobal(slider.rect().topLeft()).y() - h - self.GAP
        screen = slider.screen().availableGeometry()
        x = max(screen.left() + 4, min(global_x - w // 2, screen.right() - w - 4))
        self.move(x, top)

    def _seek(self):
        if self._loaded and self._target >= 0:
            self._player.setPosition(self._target)
            self._player.pause()  # на паузе ffmpeg отдаёт кадр нового места

    def _on_frame(self, frame):
        if not frame.isValid() or not self.isVisible():
            return
        image = frame.toImage()  # кадр не храним — сразу в картинку
        if image.isNull():
            return
        if image.height():
            self._aspect = image.width() / image.height()
        self._image = image.scaledToWidth(self.WIDTH * 2, Qt.TransformationMode.SmoothTransformation)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QColor(255, 255, 255, 40))
        p.setBrush(QColor(18, 18, 22, 235))
        p.drawRoundedRect(rect, 12, 12)
        if self._source:
            picture = QRectF(self.PAD, self.PAD, self.width() - 2 * self.PAD,
                             self.height() - 2 * self.PAD - self.TIME_HEIGHT)
            clip = QPainterPath()
            clip.addRoundedRect(picture, 8, 8)
            p.setClipPath(clip)
            if self._image is not None:
                p.drawImage(picture, self._image)
            else:
                p.fillRect(picture, QColor(0, 0, 0))
            p.setClipping(False)
            text_rect = QRectF(0, picture.bottom(), self.width(), self.TIME_HEIGHT + self.PAD)
        else:
            text_rect = QRectF(self.rect())
        font = tabular_digits(QFont(FONT_NAME))
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.DemiBold)
        p.setFont(font)
        p.setPen(QColor("white"))
        p.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, self._time)

