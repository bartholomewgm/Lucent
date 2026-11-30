"""
Область видео на Qt Quick: картинка по своим пропорциям со скруглёнными
сглаженными углами (см. video.qml).

Видео рисуется видеокартой внутри нашего окна, без отдельного системного окна
Windows, — поэтому углы гладкие, а не вырезанные «лесенкой».
"""

from pathlib import Path

from PyQt6.QtCore import Q_ARG, QMetaObject, QObject, QPoint, QRectF, Qt, QTimer, QUrl, pyqtSignal, pyqtSlot
from PyQt6.QtQuickWidgets import QQuickWidget
from PyQt6.QtWidgets import QApplication

from ui.styles import FONT_NAME

QML_FILE = Path(__file__).resolve().parent / "video.qml"


# Форматы картинки: (подпись, значение, пропорции; 0 — без принудительных)
ASPECT_MODES = (
    ("Авто", "auto", 0),
    ("16:9", "16:9", 16 / 9),
    ("4:3", "4:3", 4 / 3),
    ("21:9", "21:9", 21 / 9),
    ("Растянуть", "stretch", 0),
)


SUBTITLE_SCALES = {"small": 0.78, "medium": 1.0, "large": 1.3}
_HIDDEN = "​"  # невидимый символ вместо текста субтитров в приёмнике кадров


class _SubtitleCatcher(QObject):
    """
    Текст встроенных субтитров Qt рисует в VideoOutput сам — без настроек вида
    и вместе со служебной разметкой ASS ({\\i1}…). Поэтому, как только Qt кладёт
    текст в приёмник кадров, мы забираем его себе и заменяем невидимым символом:
    рисовать Qt нечего, а конец реплики (смена на "") мы всё равно увидим.

    Слот вызывается прямо в потоке, где Qt меняет текст (DirectConnection),
    иначе текст успел бы мелькнуть на кадре. Виджеты здесь не трогаем —
    только приёмник; сигнал caught Qt сам доставит в главный поток.
    """

    caught = pyqtSignal(str)

    def __init__(self, sink, parent=None):
        super().__init__(parent)
        self._sink = sink
        self._hiding = False
        sink.subtitleTextChanged.connect(self._on_text, Qt.ConnectionType.DirectConnection)

    @pyqtSlot(str)
    def _on_text(self, text: str):
        if self._hiding or text == _HIDDEN:
            return
        if text:
            self._hiding = True
            try:
                self._sink.setSubtitleText(_HIDDEN)
            finally:
                self._hiding = False
        self.caught.emit(text)


class VideoFrame(QQuickWidget):
    double_clicked = pyqtSignal()
    picture_changed = pyqtSignal()  # картинка сдвинулась или сменила размер
    embedded_subtitle = pyqtSignal(str)  # текст встроенной дорожки субтитров
    clicked = pyqtSignal()               # одиночный клик (не начало двойного)
    wheel_scrolled = pyqtSignal(float)   # колесо мыши: шаги, вверх — плюс
    context_menu_requested = pyqtSignal(QPoint)

    def __init__(self, radius: int, stack_on_top: bool = True):
        super().__init__()
        self.setResizeMode(QQuickWidget.ResizeMode.SizeRootObjectToView)
        if stack_on_top:
            # Прозрачный фон: вокруг видео виден стеклянный фон окна
            self.setClearColor(Qt.GlobalColor.transparent)
            self.setAttribute(Qt.WidgetAttribute.WA_AlwaysStackOnTop)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        else:
            # Мини-плеер: непрозрачное видео, поверх него — обычные виджеты панели
            self.setClearColor(Qt.GlobalColor.black)
        self.setSource(QUrl.fromLocalFile(str(QML_FILE)))
        if self.status() == QQuickWidget.Status.Error:
            raise RuntimeError("video.qml: " + "; ".join(e.toString() for e in self.errors()))

        self.rootObject().setProperty("radius", radius)
        # Сюда QMediaPlayer выводит картинку (setVideoOutput)
        self.video_output = self.rootObject().findChild(QObject, "video")
        # Сигнал приходит из потока отрисовки видео — подключаем метод виджета
        # (не lambda), чтобы Qt доставил его в главный поток
        self._sink = self.video_output.property("videoSink")
        self._sink.videoSizeChanged.connect(self._on_video_size_changed)
        self.rootObject().pictureRectChanged.connect(self.picture_changed)
        self._subtitles = _SubtitleCatcher(self._sink, self)
        self._subtitles.caught.connect(self.embedded_subtitle)
        self.rootObject().setProperty("fontFamily", FONT_NAME)

    def set_subtitle(self, text: str):
        self.rootObject().setProperty("subtitleText", text)

    def set_subtitle_style(self, size: str, background: bool):
        self.rootObject().setProperty("subtitleScale", SUBTITLE_SCALES.get(size, 1.0))
        self.rootObject().setProperty("subtitleBackground", background)

    def show_message(self, text: str):
        QMetaObject.invokeMethod(self.rootObject(), "showMessage", Q_ARG("QVariant", text))

    def _on_video_size_changed(self):
        size = self._sink.videoSize()
        aspect = size.width() / size.height() if size.height() > 0 else 0
        self.rootObject().setProperty("videoAspect", aspect)

    def picture_rect(self) -> QRectF:
        """Видимая картинка в координатах виджета"""
        return QRectF(self.rootObject().property("pictureRect"))

    def set_placeholder_color(self, color):
        self.rootObject().setProperty("placeholderColor", color)

    def set_rounded(self, rounded: bool):
        """В окне — скругление; на весь экран — видео напрямую"""
        self.rootObject().setProperty("rounded", rounded)

    def set_aspect_mode(self, mode: str):
        aspect = next((a for _, value, a in ASPECT_MODES if value == mode), 0)
        root = self.rootObject()
        root.setProperty("mode", mode if aspect == 0 else "stretch")
        root.setProperty("forcedAspect", aspect)

    # ----- Мышь: клик — пауза, двойной — полный экран, колесо — громкость -----

    def _single_click_timer(self):
        # Одиночный клик ждёт интервал двойного: иначе двойной клик (полный экран)
        # сначала ставил бы паузу, а потом снимал её
        if not hasattr(self, "_click_timer"):
            self._click_timer = QTimer(self)
            self._click_timer.setSingleShot(True)
            self._click_timer.timeout.connect(self.clicked)
        return self._click_timer

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        event.accept()  # иначе отпускание кнопки получит родитель, а не мы

    def mouseReleaseEvent(self, event):
        if getattr(self, "_after_double", False):
            # Отпускание после двойного клика — не новый одиночный клик (иначе пауза)
            self._after_double = False
        elif event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            timer = self._single_click_timer()
            timer.setInterval(QApplication.doubleClickInterval())
            timer.start()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        self._single_click_timer().stop()
        self._after_double = True
        self.double_clicked.emit()

    def wheelEvent(self, event):
        steps = event.angleDelta().y() / 120
        if steps:
            self.wheel_scrolled.emit(steps)
        event.accept()

    def contextMenuEvent(self, event):
        self.context_menu_requested.emit(event.globalPos())
