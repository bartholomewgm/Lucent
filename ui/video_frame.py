"""
Область видео на Qt Quick: картинка по своим пропорциям со скруглёнными
сглаженными углами (см. video.qml).

Видео рисуется видеокартой внутри нашего окна, без отдельного системного окна
Windows, — поэтому углы гладкие, а не вырезанные «лесенкой».
"""

from pathlib import Path

from PyQt6.QtGui import QColor, QImage, QVector4D
from PyQt6.QtCore import Q_ARG, QMetaObject, QObject, QPoint, QPointF, QRectF, Qt, QTimer, QUrl, pyqtSignal, pyqtSlot
from PyQt6.QtQuick import QQuickImageProvider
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


class _AssImages(QQuickImageProvider):
    """Картинка субтитров libass для QML: image://ass/<номер>"""

    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)
        self.image = QImage()

    def requestImage(self, image_id, requested_size):
        return self.image, self.image.size()


class VideoFrame(QQuickWidget):
    double_clicked = pyqtSignal()
    picture_changed = pyqtSignal()  # картинка сдвинулась или сменила размер
    embedded_subtitle = pyqtSignal(str)  # текст встроенной дорожки субтитров
    clicked = pyqtSignal()               # одиночный клик (не начало двойного)
    wheel_scrolled = pyqtSignal(float)   # колесо мыши: шаги, вверх — плюс
    context_menu_requested = pyqtSignal(QPoint)
    next_accepted = pyqtSignal()   # «Смотреть сейчас» на карточке следующей серии
    next_cancelled = pyqtSignal()
    skip_requested = pyqtSignal()  # «Пропустить вступление»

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
        # Субтитры ASS через libass (core/libass.py) — картинкой поверх видео
        self._ass_images = _AssImages()
        self.engine().addImageProvider("ass", self._ass_images)
        self._ass = None
        self._ass_time = None
        self._ass_serial = 0
        self._ass_timer = QTimer(self)
        self._ass_timer.setInterval(33)  # ~30 раз в секунду: караоке и анимация плавные
        self._ass_timer.timeout.connect(self._ass_tick)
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
        self.rootObject().nextAccepted.connect(self.next_accepted)
        self.rootObject().nextCancelled.connect(self.next_cancelled)
        self.rootObject().skipRequested.connect(self.skip_requested)
        self.rootObject().setProperty("fontFamily", FONT_NAME)

    def set_subtitle(self, text: str):
        self.rootObject().setProperty("subtitleText", text)

    def set_ass(self, renderer, time_fn=None):
        """Субтитры ASS через libass: renderer (core.libass.AssRenderer) и откуда брать время (мс);
        None — убрать"""
        self._ass, self._ass_time = renderer, time_fn
        if renderer is None:
            self._ass_timer.stop()
            self.rootObject().setProperty("assSource", "")
            return
        renderer.set_size(0, 0)  # новый файл или другое окно — нарисовать заново
        self._ass_timer.start()
        self._ass_tick()

    def _ass_tick(self):
        if self._ass is None:
            return
        rect = self.picture_rect()
        dpr = self.devicePixelRatioF()
        width, height = round(rect.width() * dpr), round(rect.height() * dpr)
        if width < 2 or height < 2:
            return
        video = self._sink.videoSize()
        self._ass.set_size(width, height, video.width(), video.height())
        image = self._ass.render(self._ass_time())
        if image is not None:
            self._ass_images.image = image
            self._ass_serial += 1
            self.rootObject().setProperty("assSource", f"image://ass/{self._ass_serial}")

    def set_subtitle_style(self, scale: int = 100, color: str = "#ffffff", bold: bool = False,
                           background: int = 70, outline: bool = False, position: int = 6):
        """Вид текстовых субтитров: размер в %, цвет букв, жирный, непрозрачность подложки в %
        (0 — без неё), обводка, высота над нижним краем кадра в % его высоты"""
        root = self.rootObject()
        root.setProperty("subtitleScale", max(50, min(200, scale)) / 100)
        root.setProperty("subtitleColor", QColor(color) if QColor.isValidColorName(color) else QColor("white"))
        root.setProperty("subtitleBold", bool(bold))
        root.setProperty("subtitleBackgroundOpacity", max(0, min(100, background)) / 100)
        root.setProperty("subtitleOutline", bool(outline))
        root.setProperty("subtitlePosition", max(0, min(40, position)) / 100)

    def set_enhancement(self, sharpness: int, deband: bool, anime: bool = False, fsr: bool = False,
                        grade=(0, 0, 0, 0)):
        """Улучшение картинки: резкость 0…100 % (0 — выкл), дебандинг, режим для аниме,
        увеличение AMD FSR и цвет (яркость, контраст, насыщенность, гамма: −50…50)"""
        root = self.rootObject()
        root.setProperty("sharpness", sharpness / 100 if sharpness > 0 else -1.0)
        root.setProperty("deband", deband)
        root.setProperty("anime", anime)
        root.setProperty("fsr", fsr)
        root.setProperty("grade", QVector4D(*(v / 50 for v in grade)))

    def show_next_episode(self, title: str, heading: str, watch: str, cancel: str):
        root = self.rootObject()
        for name, value in (("nextHeading", heading), ("nextWatchText", watch),
                            ("nextCancelText", cancel), ("nextProgress", 0.0), ("nextTitle", title)):
            root.setProperty(name, value)

    def set_next_progress(self, progress: float, watch_text: str = ""):
        """Сколько отсчёта прошло (0…1) и подпись кнопки с оставшимися секундами"""
        root = self.rootObject()
        root.setProperty("nextProgress", progress)
        if watch_text and root.property("nextWatchText") != watch_text:
            root.setProperty("nextWatchText", watch_text)

    def hide_next_episode(self):
        self.rootObject().setProperty("nextTitle", "")

    def set_loading(self, loading: bool):
        """Индикатор загрузки: видно, что файл открывается или поток подгружается"""
        if self.rootObject().property("loading") != loading:
            self.rootObject().setProperty("loading", loading)

    def set_skip_intro(self, text: str):
        """Кнопка «Пропустить вступление»; пустой текст — убрать"""
        if self.rootObject().property("skipText") != text:
            self.rootObject().setProperty("skipText", text)

    def set_bottom_inset(self, pixels: float):
        """Отступ карточки следующей серии и «Пропустить вступление» от низа картинки"""
        self.rootObject().setProperty("bottomInset", pixels)

    def over_button(self, pos) -> bool:
        """Над карточкой следующей серии или кнопкой «Пропустить вступление» (координаты виджета)"""
        return self._on_next_card(pos)

    def _on_next_card(self, pos) -> bool:
        """Мышь над карточкой следующей серии или кнопкой пропуска — это не клик по видео"""
        root = self.rootObject()
        return any(QRectF(root.property(name)).contains(QPointF(pos)) for name in ("nextCardRect", "skipRect"))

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
        elif self._on_next_card(event.position()):
            pass  # клик по кнопкам «Следующая серия» — не пауза
        elif event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            timer = self._single_click_timer()
            timer.setInterval(QApplication.doubleClickInterval())
            timer.start()
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self._on_next_card(event.position()):
            super().mouseDoubleClickEvent(event)  # быстрые клики по кнопкам карточки
            return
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
