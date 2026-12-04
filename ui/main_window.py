import ctypes
import sys
from pathlib import Path

from PyQt6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QFileDialog,
    QInputDialog,
    QMessageBox,
    QHBoxLayout,
)
from PyQt6.QtCore import Qt, QTimer, QElapsedTimer, QLibraryInfo, QPoint, QStandardPaths, QTranslator
from PyQt6.QtMultimedia import QMediaPlayer
from PyQt6.QtGui import QShortcut, QKeySequence, QDragEnterEvent, QDropEvent, QCursor

from ui.sidebar import SidebarWidget, SidebarDrawer
from ui.controls import ControlsWidget, format_time
from ui.fullscreen_controls import FullscreenControls
from ui.glass import GlassBackground
from ui.glass_button import GlassLook
from ui.video_frame import VideoFrame, ASPECT_MODES
from ui.mini_player import MiniPlayer
from ui.update_dialog import UpdateDialog
from ui.window_frame import (TitleBar, handle_native_event, restore_native_frame, IS_WINDOWS,
                              normal_rect, set_normal_rect)
from ui.settings_dialog import SettingsDialog
from ui.properties_dialog import PropertiesDialog
from ui.styles import T, app_style, load_fonts, set_theme, GLASS_GAP, GLASS_RADIUS

from core.player import VideoPlayer
from core.history import HistoryManager
from core.settings import Settings
from core.i18n import tr, set_language, retranslate
from core.folder_playlist import FolderPlaylist
from core.media_formats import FILE_FILTER_PATTERNS, VIDEO_EXTENSIONS, display_name, is_url, is_video, media_key
from core.thumbnailer import Thumbnailer
from core.subtitles import SUBTITLE_EXTENSIONS, is_subtitle
from core.subtitle_tracks import SubtitleTracks
from core.audio_tracks import AudioTracks
from core.external_audio import AUDIO_EXTENSIONS, is_audio_file
from core.series import find_next_episode, parse_episode, series_key
from core.chapters import credits_start, intro_skip_target, read_chapters
from core import logs
from ui.seek_preview import SeekPreview
from ui.home_screen import HomeScreen
from core import keep_awake, updater
from core.updates import UpdateChecker
from core import media_controls
from core.media_controls import MediaControls
from ui.glass import make_glass_menu
from core.ambient import AmbientColors
from core.anime_detect import AnimeDetector
from core.discord_presence import DiscordPresence
from core.libass import AssRenderer

COLOR_KEYS = ("color_brightness", "color_contrast", "color_saturation", "color_gamma")


# Windows 11 рисует вокруг окна рамку в 1 px — даже в полноэкранном режиме
_DWMWA_BORDER_COLOR = 34
_DWM_COLOR_NONE = 0xFFFFFFFE
_DWM_COLOR_DEFAULT = 0xFFFFFFFF


def set_window_border(widget, visible: bool):
    """Показать или убрать системную рамку окна (только Windows 11, иначе ничего)"""
    if sys.platform != "win32":
        return
    color = ctypes.c_uint(_DWM_COLOR_DEFAULT if visible else _DWM_COLOR_NONE)
    try:
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(int(widget.winId())), _DWMWA_BORDER_COLOR,
            ctypes.byref(color), ctypes.sizeof(color),
        )
    except (AttributeError, OSError):
        pass  # старая Windows без этого атрибута — рамки там и нет


class MainWindow(QMainWindow):
    """Главное окно видеоплеера"""

    VIDEO_EXTENSIONS = set(VIDEO_EXTENSIONS)
    RESUME_MIN_MS = 5000  # меньше — не спрашиваем и не продолжаем, начинаем сначала

    def __init__(self):
        super().__init__()

        self.setWindowTitle("Lucent")
        # Свой заголовок на стеклянном фоне; рамку Windows вернём после показа окна
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self._native_frame_ready = False
        self.resize(1280, 800)
        self.setAcceptDrops(True)

        self.last_folder = str(Path.home())
        self.current_file_path = None
        self._pending_position = 0

        self.settings = Settings(self)
        # Тема — до создания виджетов: они берут цвета из палитры при построении
        load_fonts()  # до создания виджетов
        set_theme(self.settings.get("theme"))
        # Язык — тоже до создания виджетов; переводы самого Qt (кнопки «Да/Нет» и т.п.)
        self._qt_translator = QTranslator(self)
        self._set_language(self.settings.get("language"))
        self.player = VideoPlayer()
        self.history = HistoryManager()
        self.sidebar = SidebarWidget()
        self.drawer = SidebarDrawer(self.sidebar, GLASS_GAP)
        self.controls = ControlsWidget()
        self.fs_controls = FullscreenControls(self, self.settings.get("skip_seconds"))
        self.playlist = self.sidebar.playlist
        self.title_bar = TitleBar(self)
        self.folder_playlist = FolderPlaylist(self.VIDEO_EXTENSIONS, self)
        self.thumbnailer = Thumbnailer(self)
        self.subtitles = SubtitleTracks(self.player, self.settings, self)
        self.audio = AudioTracks(self.player, self.settings, self)
        self.seek_preview = SeekPreview()
        self.updates = UpdateChecker(self.settings, self)
        self.update_dialog = None  # окно «Вышла новая версия», пока открыто
        # Медиакнопки клавиатуры и наушников, панель Windows с названием видео
        self.media_controls = MediaControls(self)
        self.media_controls.button_pressed.connect(self._on_media_button)
        self.updates.update_available.connect(self._on_update_available)
        QTimer.singleShot(4000, self.updates.check_if_due)  # не в момент запуска — окно уже открыто
        self._folder_items = set()  # видео, пришедшие из папки-плейлиста

        self.setup_ui()
        self.setup_connections()
        self.setup_shortcuts()

        self.setStyleSheet(app_style())
        self._apply_settings()
        self.home.open_requested.connect(self.load_video)
        self.home.forget_requested.connect(self._forget_unfinished)
        self.home.thumbnail_wanted.connect(self.thumbnailer.request)
        self.thumbnailer.ready.connect(self.home.on_thumbnail)
        self.thumbnailer.failed.connect(self.home.on_thumbnail_failed)
        self._refresh_home()

        # Полноэкранный режим: опрашиваем позицию курсора, а не события мыши —
        # так смена раскладки и всплывающая панель не дают ложных «движений»
        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(100)
        self._idle_timer.timeout.connect(self._check_fullscreen_idle)
        self._idle_clock = QElapsedTimer()
        self._last_cursor_pos = None
        self._cursor_hidden = False
        # Полноэкранный режим видео — свой признак, не isFullScreen(): развёрнутое окно без
        # рамки во весь экран (панель задач скрыта) Qt сам помечает как «полный экран»
        self.video_fullscreen = False
        self._was_maximized = False
        self._normal_rect = None   # обычный размер окна до полного экрана из развёрнутого

        self.autosave_timer = QTimer(self)
        self.autosave_timer.timeout.connect(self._autosave_position)
        self.autosave_timer.start(15000)

        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def setup_ui(self):
        # Область видео: картинка по своим пропорциям, со скруглёнными углами
        self.video_container = VideoFrame(GLASS_RADIUS)
        self.player.set_video_output(self.video_container.video_output)
        self.ambient = AmbientColors(self.player.video_sink(), self)
        self.anime_detector = AnimeDetector(self)  # Anime4K «Авто»: аниме или нет
        self._ass = None                            # субтитры ASS через libass (core/libass.py)
        self.presence = DiscordPresence()           # статус в Discord (если включён в настройках)
        self.presence.set_enabled(self.settings.get("discord_presence"))
        self._presence_position = 0
        self.mini = None           # мини-плеер создаётся при первом открытии
        self._mini_active = False
        self.video_container.double_clicked.connect(self.toggle_fullscreen)
        self.video_container.clicked.connect(self._on_video_clicked)
        self.video_container.wheel_scrolled.connect(self._on_video_wheel)
        self.video_container.context_menu_requested.connect(self._show_video_menu)
        self.last_snapshot = None
        # «Следующая серия»: отсчёт до автоматического включения
        self._next_episode = None
        self._next_clock = QElapsedTimer()
        self._next_timer = QTimer(self)
        self._next_timer.setInterval(40)
        self._next_timer.timeout.connect(self._tick_next_episode)
        self.video_container.next_accepted.connect(self._accept_next_episode)
        self.video_container.next_cancelled.connect(self._cancel_next_episode)
        self.video_container.skip_requested.connect(self._skip_intro)
        self._chapters = []         # главы текущего видео (core/chapters.py)
        self._awaiting_start = False  # открыли видео, а оно ещё не пошло — индикатор загрузки
        self._next_dismissed = False
        self._credits_offered = False

        # Выдвижной плейлист | видео (отступ между ними входит в ширину drawer)
        content = QWidget()
        content_layout = QHBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        content_layout.addWidget(self.drawer)
        content_layout.addWidget(self.video_container, stretch=1)
        # Когда ничего не играет — «Продолжить просмотр» на месте видео
        self.home = HomeScreen()
        self.home.hide()
        content_layout.addWidget(self.home, stretch=1)

        root = GlassBackground()
        self.root = root
        # Заголовок — на всю ширину окна (кнопки окна вплотную к углу, как у Windows),
        # остальное — с общими стеклянными отступами
        body = QWidget()
        self.body_layout = QVBoxLayout(body)
        self.body_layout.setContentsMargins(GLASS_GAP, GLASS_GAP, GLASS_GAP, GLASS_GAP)
        self.body_layout.setSpacing(GLASS_GAP)
        self.body_layout.addWidget(content, stretch=1)
        self.body_layout.addWidget(self.controls)

        root_layout = QVBoxLayout()
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        root_layout.addWidget(self.title_bar)
        root_layout.addWidget(body, stretch=1)
        root.setLayout(root_layout)

        self.setCentralWidget(root)
        root.set_focus_widget(self.video_container)  # ореол цветов видео — вокруг картинки
        self.video_container.set_placeholder_color(T.color("placeholder"))

    def _set_glass_layout(self, glass: bool):
        """Стеклянная раскладка с отступами или «голое» видео на весь экран"""
        gap = GLASS_GAP if glass else 0
        self.body_layout.setContentsMargins(gap, gap, gap, gap)
        self.body_layout.setSpacing(gap)
        self.title_bar.setVisible(glass)
        self.root.plain = not glass
        self.root.update()
        self.video_container.set_rounded(glass)

    def setup_connections(self):
        # Сайдбар
        self.sidebar.open_clicked.connect(self.open_file)

        # Кнопки управления
        self.controls.prev_button.clicked.connect(self.prev_video)
        self.controls.play_button.clicked.connect(self.play_pause)
        self.controls.next_button.clicked.connect(self.next_video)
        self.controls.rewind_button.clicked.connect(lambda: self.player.backward(self._skip_ms()))
        self.controls.skip_button.clicked.connect(lambda: self.player.forward(self._skip_ms()))
        self.title_bar.settings_button.clicked.connect(self.open_settings)
        self.controls.fullscreen_button.clicked.connect(self.toggle_fullscreen)
        self.controls.mini_button.clicked.connect(self.enter_mini)

        # Плейлист: кнопка в нижней панели крутится в такт выезду панели
        self.controls.playlist_button.clicked.connect(self.drawer.toggle)
        self.drawer.openness_changed.connect(self.controls.playlist_button.set_progress)
        self.drawer.toggled.connect(self._update_playlist_tooltip)

        # Полноэкранная панель
        fs = self.fs_controls
        fs.prev_button.clicked.connect(self.prev_video)
        fs.rewind_button.clicked.connect(lambda: self.player.backward(self._skip_ms()))
        fs.play_button.clicked.connect(self.play_pause)
        fs.skip_button.clicked.connect(lambda: self.player.forward(self._skip_ms()))
        fs.next_button.clicked.connect(self.next_video)
        fs.mute_button.clicked.connect(self.controls.toggle_mute)
        fs.exit_button.clicked.connect(self.exit_fullscreen)
        fs.position_slider.seek_requested.connect(self.player.set_position)
        self.controls.muted_changed.connect(fs.set_muted)
        fs.volume_slider.valueChanged.connect(self.controls.volume_slider.setValue)
        self.controls.volume_slider.valueChanged.connect(fs.set_volume)

        # Ползунки
        self.controls.volume_slider.valueChanged.connect(self._on_volume_changed)
        self.controls.position_slider.seek_requested.connect(self.player.set_position)
        self.controls.position_slider.valueChanged.connect(
            lambda value: self.controls.update_time_display(value, self.player.duration())
        )

        # Скорость
        self.controls.speed_changed.connect(self.change_speed)
        self.controls.aspect_changed.connect(lambda mode: self.settings.set("aspect_mode", mode))

        # Плейлист
        self.playlist.itemDoubleClicked.connect(self.play_selected_video)
        self.playlist.remove_requested.connect(self.remove_from_queue)
        self.playlist.properties_requested.connect(self.open_properties)
        self.playlist.clear_requested.connect(self._clear_queue)
        self.playlist.shuffle_requested.connect(lambda: self.playlist.shuffle(self.current_file_path))
        self.controls.properties_clicked.connect(self.open_properties)

        # Сигналы плеера
        self.player.position_changed.connect(self.update_position)
        self.player.duration_changed.connect(self.update_duration)
        self.player.media_state_changed.connect(self.on_media_state_changed)
        self.player.error_occurred.connect(self.handle_player_error)
        self.player.finished.connect(self._on_video_finished)
        self.thumbnailer.ready.connect(self._on_thumbnail_ready)
        self.ambient.palette_changed.connect(self._on_ambient_palette)
        self.anime_detector.decided.connect(self._on_anime_decided)
        # Японская звуковая дорожка — почти наверняка аниме: «Авто» решает сразу
        self.audio.tracks_changed.connect(self._check_japanese_track)
        # Продолжение с места остановки — только когда файл загружен
        self.player.media_ready.connect(self._apply_pending_position)
        self.player.media_ready.connect(self._load_chapters)
        self.player.player.mediaStatusChanged.connect(self._update_loading)

        # Субтитры: текст показывают оба окна видео (главное и мини-плеер)
        self.controls.subtitle_button.clicked.connect(
            lambda: self._show_subtitle_menu(self.controls.subtitle_button))
        fs.subtitle_button.clicked.connect(lambda: self._show_subtitle_menu(fs.subtitle_button))
        self.video_container.embedded_subtitle.connect(self.subtitles.on_embedded_text)
        self.subtitles.text_changed.connect(self._show_subtitle_text)
        self.subtitles.ass_changed.connect(self._on_ass_changed)
        self.subtitles.message.connect(self._show_video_message)
        # Звуковые дорожки: кнопка видна, только когда их больше одной
        self.controls.audio_button.clicked.connect(lambda: self._show_audio_menu(self.controls.audio_button))
        fs.audio_button.clicked.connect(lambda: self._show_audio_menu(fs.audio_button))
        self.audio.tracks_changed.connect(self._update_audio_button)
        self.controls.more_button.clicked.connect(lambda: self._show_more_menu(self.controls.more_button))
        fs.more_button.clicked.connect(lambda: self._show_more_menu(fs.more_button))
        self.audio.message.connect(self._show_video_message)
        # Превью кадра над полосой перемотки
        for slider in (self.controls.position_slider, fs.position_slider):
            slider.hovered.connect(lambda ms, x, s=slider: self.seek_preview.show_at(ms, x, s))
            slider.hover_left.connect(self.seek_preview.hide_preview)

        self.settings.changed.connect(self._on_setting_changed)
        self.folder_playlist.added.connect(self._on_folder_video_added)
        self.folder_playlist.removed.connect(self._on_folder_video_removed)

    def setup_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+O"), self).activated.connect(self.open_file)
        QShortcut(QKeySequence("F"), self).activated.connect(self.toggle_fullscreen)
        QShortcut(QKeySequence("F11"), self).activated.connect(self.toggle_fullscreen)
        QShortcut(QKeySequence("Esc"), self).activated.connect(self.exit_fullscreen)
        QShortcut(QKeySequence("Space"), self).activated.connect(self.play_pause)
        QShortcut(QKeySequence("K"), self).activated.connect(self.play_pause)
        QShortcut(QKeySequence("Right"), self).activated.connect(lambda: self.player.forward(5000))
        QShortcut(QKeySequence("Left"), self).activated.connect(lambda: self.player.backward(5000))
        QShortcut(QKeySequence("L"), self).activated.connect(lambda: self.player.forward(5000))
        QShortcut(QKeySequence("J"), self).activated.connect(lambda: self.player.backward(5000))
        QShortcut(QKeySequence("Ctrl+Right"), self).activated.connect(lambda: self.player.forward(30000))
        QShortcut(QKeySequence("Ctrl+Left"), self).activated.connect(lambda: self.player.backward(30000))
        QShortcut(QKeySequence("Up"), self).activated.connect(self._volume_up)
        QShortcut(QKeySequence("Down"), self).activated.connect(self._volume_down)
        QShortcut(QKeySequence("M"), self).activated.connect(self.controls.toggle_mute)
        QShortcut(QKeySequence("N"), self).activated.connect(self.next_video)
        QShortcut(QKeySequence("P"), self).activated.connect(self.prev_video)
        QShortcut(QKeySequence("["), self).activated.connect(lambda: self.controls.cycle_speed(-1))
        QShortcut(QKeySequence("]"), self).activated.connect(lambda: self.controls.cycle_speed(1))
        QShortcut(QKeySequence("Backspace"), self).activated.connect(self.controls.reset_speed)
        QShortcut(QKeySequence("Home"), self).activated.connect(lambda: self.player.set_position(0))
        QShortcut(QKeySequence("End"), self).activated.connect(
            lambda: self.player.set_position(self.player.duration())
        )
        QShortcut(QKeySequence("Ctrl+Q"), self).activated.connect(self.close)
        QShortcut(QKeySequence("F5"), self).activated.connect(self.reload_video)
        QShortcut(QKeySequence("Ctrl+L"), self).activated.connect(self.drawer.toggle)
        QShortcut(QKeySequence("Ctrl+,"), self).activated.connect(self.open_settings)
        QShortcut(QKeySequence("A"), self).activated.connect(self.cycle_aspect_mode)
        QShortcut(QKeySequence("Ctrl+I"), self).activated.connect(self.open_properties)
        QShortcut(QKeySequence("Ctrl+M"), self).activated.connect(self.enter_mini)
        QShortcut(QKeySequence("Delete"), self).activated.connect(self.playlist.request_remove_current)
        # Субтитры, как в VLC: V (и C) — следующая дорожка, G/H — раньше/позже на 50 мс
        for key in ("C", "V"):
            QShortcut(QKeySequence(key), self).activated.connect(self.subtitles.cycle)
        QShortcut(QKeySequence("B"), self).activated.connect(self.audio.cycle)  # как в VLC
        QShortcut(QKeySequence("Shift+S"), self).activated.connect(self.take_snapshot)
        QShortcut(QKeySequence("Ctrl+U"), self).activated.connect(self.open_url)
        QShortcut(QKeySequence("G"), self).activated.connect(
            lambda: self.subtitles.change_delay(-SubtitleTracks.DELAY_STEP_MS))
        QShortcut(QKeySequence("H"), self).activated.connect(
            lambda: self.subtitles.change_delay(SubtitleTracks.DELAY_STEP_MS))

    # --- Настройки ---

    def _apply_settings(self):
        """Применить сохранённые настройки при запуске"""
        if self.settings.get("remember_volume"):
            self.controls.volume_slider.setValue(self.settings.get("volume"))
        self._set_skip_seconds(self.settings.get("skip_seconds"))
        self.ambient.enabled = self.settings.get("ambient_background")
        self._set_aspect_mode(self.settings.get("aspect_mode"))
        self._apply_subtitle_style()
        self._load_folder_playlist()
        self._restore_queue()

    def _restore_queue(self):
        """Очередь, собранная вручную в прошлый раз (видео из папки-плейлиста — отдельно)"""
        if not self.settings.get("remember_queue"):
            return
        for path in self.settings.get("queue"):
            if is_url(path) or Path(path).is_file():
                self.playlist.add_video(path)

    def _save_queue(self):
        manual = [p for p in self.playlist.video_files if p not in self._folder_items]
        self.settings.set("queue", manual if self.settings.get("remember_queue") else [])

    def _clear_queue(self):
        """Очистить очередь; играющее видео остаётся"""
        for path in list(self.playlist.video_files):
            if path != self.current_file_path:
                self._folder_items.discard(path)
                self.playlist.remove_path(path)

    def _on_setting_changed(self, key: str, value):
        if key == "skip_seconds":
            self._set_skip_seconds(value)
        elif key in ("playlist_folder", "watch_folder", "folder_sort"):
            self._load_folder_playlist()
        elif key == "aspect_mode":
            self._set_aspect_mode(value)
        elif key == "theme":
            self.apply_theme(value)
        elif key == "language":
            self.apply_language(value)
        elif key in ("subtitle_size", "subtitle_background", "sharpness_level", "deband", "fsr", *COLOR_KEYS):
            self._apply_subtitle_style()
        elif key == "discord_presence":
            self.presence.set_enabled(value)
            self._update_presence()
        elif key in ("anime4k_mode", "anime4k_series"):
            self._start_anime_detection()
        elif key == "ambient_background":
            self.ambient.enabled = value
            self.ambient.reset()
            if not value:
                self.root.reset_colors()

    # --- Папка-плейлист ---

    def _load_folder_playlist(self):
        """(Пере)загрузить видео из папки-плейлиста; добавленные вручную не трогаем"""
        for path in self._folder_items:
            if path != self.current_file_path:
                self.playlist.remove_path(path)
        self._folder_items.clear()
        self.folder_playlist.stop()

        folder = self.settings.get("playlist_folder")
        if not folder or not Path(folder).is_dir():
            return
        files = self.folder_playlist.start(
            folder, self.settings.get("watch_folder"), self.settings.get("folder_sort")
        )
        for path in files:
            self._on_folder_video_added(path)
        if self.current_file_path:
            self.playlist.select_video(self.current_file_path)

    def _on_folder_video_added(self, path: str):
        self._folder_items.add(path)
        self.playlist.add_video(path)

    def _on_folder_video_removed(self, path: str):
        # Играющее сейчас не выдёргиваем: уберём, когда переключатся на другое
        if path != self.current_file_path:
            self._folder_items.discard(path)
            self.playlist.remove_path(path)

    def _drop_deleted_folder_items(self):
        for path in list(self._folder_items):
            if path != self.current_file_path and not Path(path).exists():
                self._folder_items.discard(path)
                self.playlist.remove_path(path)

    def _set_language(self, code: str):
        set_language(code)
        app = QApplication.instance()
        app.removeTranslator(self._qt_translator)
        path = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        if self._qt_translator.load(f"qtbase_{code}", path):
            app.installTranslator(self._qt_translator)

    def apply_language(self, code: str):
        """Сменить язык на лету: постоянные надписи (bind) и те, что зависят от состояния"""
        self._set_language(code)
        retranslate()
        self.title_bar.update_state()
        self._update_playlist_tooltip(self.drawer.is_open())
        self._set_skip_seconds(self.settings.get("skip_seconds"))
        self.controls.set_aspect_text(self.settings.get("aspect_mode"))
        self.controls.update_track_info(self.current_file_path, self.player.duration())

    def _update_playlist_tooltip(self, is_open: bool):
        self.controls.playlist_button.setToolTip(
            tr("Скрыть плейлист (Ctrl+L)" if is_open else "Показать плейлист (Ctrl+L)"))

    # --- «Продолжить просмотр» ---

    HOME_ITEMS = 12

    def _refresh_home(self):
        """Ничего не играет и есть недосмотренное — экран «Продолжить просмотр», иначе видео"""
        items = []
        if not self.current_file_path:
            items = [(path, position, duration) for path, position, duration in self.history.unfinished(40)
                     if is_url(path) or Path(path).is_file()][:self.HOME_ITEMS]
        if items:
            self.home.set_items(items)
        self.home.setVisible(bool(items))
        self.video_container.setVisible(not items)

    def _forget_unfinished(self, path: str):
        self.history.forget(path)
        self._refresh_home()

    def apply_theme(self, name: str):
        """Сменить тему на лету: палитра, затем стили всех частей окна"""
        set_theme(name)
        self.setStyleSheet(app_style())
        for part in (self.title_bar, self.sidebar, self.controls, self.root, self.home):
            part.apply_theme()
        GlassLook.retheme_all()
        self.video_container.set_placeholder_color(T.color("placeholder"))
        for widget in self.findChildren(QWidget):
            widget.update()

    def _set_aspect_mode(self, mode: str):
        if mode not in [value for _, value, _ in ASPECT_MODES]:
            # Формат из старой версии, которого больше нет (например, «Заполнить»)
            self.settings.set("aspect_mode", "auto")
            return
        self.video_container.set_aspect_mode(mode)
        self.controls.set_aspect_text(mode)

    def cycle_aspect_mode(self):
        """Клавиша A: следующий формат по кругу"""
        values = [value for _, value, _ in ASPECT_MODES]
        current = self.settings.get("aspect_mode")
        index = values.index(current) if current in values else 0
        self.settings.set("aspect_mode", values[(index + 1) % len(values)])

    def _set_skip_seconds(self, seconds: int):
        for btn in (self.controls.rewind_button, self.controls.skip_button,
                    self.fs_controls.rewind_button, self.fs_controls.skip_button):
            btn.set_seconds(seconds)

    def _skip_ms(self) -> int:
        return self.settings.get("skip_seconds") * 1000

    def _on_update_available(self, version: str, url: str, notes: str):
        """Вышла новая версия: окно с описанием, установка прямо отсюда (ui/update_dialog.py)"""
        if self.update_dialog is not None:
            self.update_dialog.raise_()
            self.update_dialog.activateWindow()
            return
        # Над открытыми настройками (проверка по кнопке), иначе их модальность закроет окно от мыши
        parent = QApplication.activeModalWidget() or self
        dialog = UpdateDialog(version, notes, url, self.updates.setup_url, self.updates.setup_sha256, parent)
        dialog.skipped.connect(lambda v: self.settings.set("skipped_version", v))
        dialog.install_ready.connect(self._install_update)
        dialog.destroyed.connect(lambda: setattr(self, "update_dialog", None))
        self.update_dialog = dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _install_update(self, setup: str):
        """Установщик скачан и проверен: запомнить видео, запустить установку и выйти —
        файлы работающей программы Windows заменить не даст. Установщик откроет Lucent снова"""
        if self.current_file_path:
            self.settings.set("resume_after_update", self.current_file_path)
        if not updater.install(setup):
            self.settings.set("resume_after_update", "")
            QMessageBox.warning(self, "Lucent", tr("Не удалось запустить установку обновления."))
            if self.update_dialog is not None:
                self.update_dialog.close()
            return
        for widget in QApplication.topLevelWidgets():  # настройки и прочие окна — тоже
            if widget is not self and widget.isVisible():
                widget.close()
        self.close()
        QApplication.quit()

    def open_settings(self):
        dialog = SettingsDialog(self.settings, self, self.updates)
        dialog.history_cleared.connect(self.history.clear_history)
        dialog.exec()

    # --- Drag & Drop ---

    @staticmethod
    def _dropped_files(event, check) -> list:
        return [url.toLocalFile() for url in event.mimeData().urls()
                if url.isLocalFile() and check(url.toLocalFile())]

    def dragEnterEvent(self, event: QDragEnterEvent):
        # Видео — всегда; файл субтитров — только к открытому видео.
        # Иначе курсор показывает «нельзя», а не «добавить»
        if (self._dropped_files(event, is_video)
                or (self.current_file_path and self._dropped_files(event, is_subtitle))
                or (self.current_file_path and self._dropped_files(event, is_audio_file))):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent):
        self.open_files(self._dropped_files(event, is_video))
        if self.current_file_path:
            for path in self._dropped_files(event, is_subtitle):
                self._add_subtitle_file(path)
            for path in self._dropped_files(event, is_audio_file):
                self._add_audio_file(path)

    # --- Громкость ---

    def _on_volume_changed(self, value: int):
        self.player.set_volume(value)
        if value > 0:
            self.controls.set_muted(False)
        elif not self.controls._muted:
            # Ползунок увели в ноль — значок «без звука»; M вернёт прежнюю громкость
            self.controls.set_muted(True)

    def _volume_up(self):
        v = min(100, self.controls.volume_slider.value() + 5)
        self.controls.volume_slider.setValue(v)

    def _volume_down(self):
        v = max(0, self.controls.volume_slider.value() - 5)
        self.controls.volume_slider.setValue(v)

    # --- Полноэкранный режим ---

    def toggle_fullscreen(self):
        self.seek_preview.hide_preview()  # полоса, над которой оно висело, сейчас пропадёт
        if self.video_fullscreen:
            self.video_fullscreen = False
            self._idle_timer.stop()
            self.fs_controls.hide_now()
            self._show_cursor()
            set_window_border(self, True)
            # Было развёрнуто — снова развёрнуто, а не маленькое окно
            self.showMaximized() if self._was_maximized else self.showNormal()
            restore_native_frame(self)  # Qt при выходе из полного экрана сбрасывает стиль рамки
            if self._was_maximized and self._normal_rect:
                set_normal_rect(self, self._normal_rect)  # «Свернуть в окно» — прежние размер и место
            self._set_glass_layout(True)
            self.drawer.setVisible(True)
            self.controls.setVisible(True)
        else:
            self._was_maximized = self.isMaximized()
            self._normal_rect = None
            if self._was_maximized:
                # Иначе на выходе Qt сначала покажет обычный размер, потом развернёт — мигание
                self._normal_rect = normal_rect(self)
                set_normal_rect(self)
            self.video_fullscreen = True
            self.showFullScreen()
            set_window_border(self, False)
            self._set_glass_layout(False)
            self.drawer.setVisible(False)
            self.controls.setVisible(False)
            self._last_cursor_pos = QCursor.pos()
            self._idle_clock.start()
            self.fs_controls.show_animated()
            self._idle_timer.start()

    def exit_fullscreen(self):
        if self.video_fullscreen:
            self.toggle_fullscreen()

    # --- Мини-плеер ---

    def _create_mini(self):
        self.mini = MiniPlayer(self.root, self.settings.get("skip_seconds"))
        self.mini.back_requested.connect(self.exit_mini)
        self.mini.play_pause_requested.connect(self.play_pause)
        c = self.mini.controls
        c.rewind_button.clicked.connect(lambda: self.player.backward(self._skip_ms()))
        c.skip_button.clicked.connect(lambda: self.player.forward(self._skip_ms()))
        c.position_slider.seek_requested.connect(self.player.set_position)
        c.prev_button.clicked.connect(self.prev_video)
        c.next_button.clicked.connect(self.next_video)
        # Громкость — общая с главной панелью
        c.mute_button.clicked.connect(self.controls.toggle_mute)
        c.volume_slider.valueChanged.connect(self.controls.volume_slider.setValue)
        self.controls.volume_slider.valueChanged.connect(c.set_volume)
        self.controls.muted_changed.connect(c.set_muted)
        c.set_volume(self.controls.volume_slider.value())
        c.set_muted(self.controls._muted)
        # Клавиши из подсказок кнопок работают и в окне мини-плеера
        for key, slot in (("P", self.prev_video), ("N", self.next_video), ("M", self.controls.toggle_mute),
                          ("Up", self._volume_up), ("Down", self._volume_down)):
            QShortcut(QKeySequence(key), self.mini).activated.connect(slot)
        self.mini.video.embedded_subtitle.connect(self.subtitles.on_embedded_text)
        self.mini.video.next_accepted.connect(self._accept_next_episode)
        self.mini.video.next_cancelled.connect(self._cancel_next_episode)
        self.mini.video.skip_requested.connect(self._skip_intro)
        self._apply_subtitle_style()
        self.mini.video.set_subtitle(self.subtitles.text)  # реплика, что уже на экране

    # --- Субтитры ---

    def _video_frames(self):
        return [self.video_container] + ([self.mini.video] if self.mini else [])

    def _apply_subtitle_style(self):
        for frame in self._video_frames():
            frame.set_subtitle_style(self.settings.get("subtitle_size"), self.settings.get("subtitle_background"))
            frame.set_enhancement(self.settings.get("sharpness_level"), self.settings.get("deband"),
                                  self._anime_wanted(), self.settings.get("fsr"),
                                  tuple(self.settings.get(k) for k in COLOR_KEYS))
        self._apply_ass()

    # --- Субтитры ASS через libass: рисует то окно, где сейчас видео (главное или мини) ---

    def _on_ass_changed(self, path):
        if self._ass is not None:
            self._ass.close()
        self._ass = None
        if path is not None:
            try:
                self._ass = AssRenderer(path)
            except (OSError, ValueError) as error:
                logs.log.warning("libass: %s", error)
                self.subtitles.libass_failed(path)  # тогда — простым текстом
        self._apply_ass()

    def _apply_ass(self):
        active = self.mini.video if (self._mini_active and self.mini) else self.video_container
        for frame in self._video_frames():
            frame.set_ass(self._ass if frame is active else None, self._ass_time)

    def _ass_time(self) -> int:
        return self.player.get_position() - self.subtitles.delay_ms

    # --- Anime4K: Выкл / Авто / Всегда; выбор для сериала в меню видео главнее ---

    def _anime_series(self) -> str:
        path = self.current_file_path
        return series_key(display_name(path)) if path else ""

    def _anime_override(self):
        """True/False — выбрано в меню видео для этого сериала (фильма); None — не выбирали"""
        key = self._anime_series()
        for item in self.settings.get("anime4k_series"):
            state, _, name = item.partition(":")
            if key and name == key:
                return state == "on"
        return None

    def _anime_wanted(self) -> bool:
        mode = self.settings.get("anime4k_mode")
        if mode == "off" or not self.current_file_path:
            return False
        override = self._anime_override()
        if override is not None:
            return override
        return mode == "always" or self.anime_detector.result is True

    def _start_anime_detection(self):
        """Новое видео или сменили режим: в «Авто» без выбора в меню — смотреть первые кадры"""
        self.anime_detector.stop()
        self.anime_detector.result = None
        if (self.settings.get("anime4k_mode") == "auto" and self.current_file_path
                and self._anime_override() is None):
            self.anime_detector.start(self.player.video_sink(), self.current_file_path)
        self._apply_subtitle_style()

    def _check_japanese_track(self):
        if "ja" in self.audio.languages():
            self.anime_detector.japanese_track()

    def _on_anime_decided(self, anime: bool):
        self._apply_subtitle_style()
        if anime and self._anime_wanted():
            self._show_video_message(tr("Anime4K включён — похоже на аниме"))

    def _toggle_anime_for_series(self):
        """Пункт меню видео: включить или выключить Anime4K для всего сериала (фильма)"""
        key = self._anime_series()
        if not key:
            return
        enable = not self._anime_wanted()
        items = [i for i in self.settings.get("anime4k_series") if i.partition(":")[2] != key]
        self.settings.set("anime4k_series", items + [("on:" if enable else "off:") + key])
        self._show_video_message(tr("Anime4K включён") if enable else tr("Anime4K выключен"))

    def _show_subtitle_text(self, text: str):
        for frame in self._video_frames():
            frame.set_subtitle(text)

    def _show_video_message(self, text: str):
        frame = self.mini.video if self._mini_active else self.video_container
        frame.show_message(text)

    @staticmethod
    def _popup_above(menu, button):
        menu.exec(button.mapToGlobal(button.rect().topLeft()) - QPoint(0, menu.sizeHint().height() + 6))

    def _show_subtitle_menu(self, button):
        if self.current_file_path:
            menu = make_glass_menu(self)
            self._fill_subtitle_menu(menu)
            self._popup_above(menu, button)

    def _fill_subtitle_menu(self, menu):
        """Дорожки субтитров, свой файл, сдвиг по времени"""
        for key, label in self.subtitles.tracks():
            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(key == self.subtitles.active)
            action.triggered.connect(lambda _=False, k=key: self.subtitles.select(k))
        menu.addSeparator()
        menu.addAction(tr("Загрузить файл субтитров…")).triggered.connect(self.open_subtitle_file)
        from_file = bool(self.subtitles.active and self.subtitles.active[0] == "file")
        if from_file:
            menu.addSeparator()
            step = SubtitleTracks.DELAY_STEP_MS
            menu.addAction(tr("Раньше на {} мс (G)").format(step)).triggered.connect(
                lambda: self.subtitles.change_delay(-step))
            menu.addAction(tr("Позже на {} мс (H)").format(step)).triggered.connect(
                lambda: self.subtitles.change_delay(step))
            if self.subtitles.delay_ms:
                menu.addAction(tr("Сбросить задержку ({} мс)").format(f"{self.subtitles.delay_ms:+d}")).triggered.connect(
                    lambda: self.subtitles.change_delay(0))

    def _update_audio_button(self):
        """Звуковые дорожки теперь в меню «⋯» — отдельной кнопки на панели нет"""
        self.controls.audio_button.hide()
        self.fs_controls.audio_button.hide()

    def _show_more_menu(self, button):
        """Меню «⋯» — настройки воспроизведения: скорость, формат, звук, субтитры.
        Действия (снимок, свойства, полный экран…) — в меню по правому клику на видео"""
        menu = make_glass_menu(self)
        speed = self._submenu(menu, tr("Скорость"))
        current = self.controls.speed_button.text()
        for text in self.controls.SPEEDS:
            action = speed.addAction(tr("Обычная") if text == "1.0x" else text)
            action.setCheckable(True)
            action.setChecked(text == current)
            action.triggered.connect(lambda _=False, t=text: self._set_speed(float(t[:-1])))
        aspect = self._submenu(menu, tr("Формат картинки"))
        mode = self.settings.get("aspect_mode")
        for label, value, _ in ASPECT_MODES:
            action = aspect.addAction(tr(label))
            action.setCheckable(True)
            action.setChecked(value == mode)
            action.triggered.connect(lambda _=False, v=value: self.settings.set("aspect_mode", v))
        if self.current_file_path:
            # Всегда: даже с одной дорожкой можно открыть озвучку файлом
            self._fill_audio_menu(self._submenu(menu, tr("Звуковая дорожка")))
            self._fill_subtitle_menu(self._submenu(menu, tr("Субтитры")))
        self._popup_above(menu, button)

    def _show_audio_menu(self, button):
        menu = make_glass_menu(self)
        self._fill_audio_menu(menu)
        self._popup_above(menu, button)

    def _fill_audio_menu(self, menu):
        tracks = self.audio.tracks()
        if len(tracks) > 1:
            for index, label in tracks:
                action = menu.addAction(label)
                action.setCheckable(True)
                action.setChecked(index == self.audio.active)
                action.triggered.connect(lambda _=False, i=index: self.audio.select(i))
            menu.addSeparator()
        if self.current_file_path and not is_url(self.current_file_path):
            menu.addAction(tr("Загрузить озвучку…")).triggered.connect(self.open_audio_file)

    def open_audio_file(self):
        """Озвучка отдельным файлом (.mka, .ac3, .aac…), выбранная вручную"""
        if not self.current_file_path or is_url(self.current_file_path):
            return
        patterns = " ".join(f"*{ext}" for ext in AUDIO_EXTENSIONS)
        path, _ = QFileDialog.getOpenFileName(
            self, tr("Загрузить озвучку…"), str(Path(self.current_file_path).parent),
            tr("Озвучка ({})").format(patterns))
        if path:
            self._add_audio_file(path)

    def _add_audio_file(self, path: str):
        if not self.audio.add_file(path):
            QMessageBox.warning(self, tr("Ошибка"), tr("Не удалось открыть озвучку:\n{}").format(path))

    # --- Мышь над видео, меню по правому клику, снимок кадра ---

    def _on_video_clicked(self):
        if self.settings.get("click_to_pause"):
            self.play_pause()

    def _on_video_wheel(self, steps: float):
        value = self.controls.volume_slider.value() + round(steps * 5)
        self.controls.volume_slider.setValue(max(0, min(100, value)))
        self._show_video_message(tr("Громкость: {}%").format(self.controls.volume_slider.value()))

    def _show_video_menu(self, pos):
        menu = make_glass_menu(self)
        if self.current_file_path:  # пауза — большой кнопкой или кликом по видео, здесь не нужна
            menu.addAction(tr("Снимок кадра (Shift+S)")).triggered.connect(self.take_snapshot)
            menu.addSeparator()
        menu.addAction(tr("Добавить видео (Ctrl+O)")).triggered.connect(self.open_file)
        menu.addAction(tr("Открыть ссылку… (Ctrl+U)")).triggered.connect(self.open_url)
        if self.current_file_path:
            menu.addSeparator()
            menu.addAction(tr("Выйти из полного экрана (Esc)") if self.video_fullscreen
                           else tr("Полный экран (F)")).triggered.connect(self.toggle_fullscreen)
            if not self.video_fullscreen:
                menu.addAction(tr("Мини-плеер (Ctrl+M)")).triggered.connect(self.enter_mini)
            menu.addAction(tr("Свойства (Ctrl+I)")).triggered.connect(self.open_properties)
            if self.settings.get("anime4k_mode") != "off":
                menu.addSeparator()
                series = parse_episode(display_name(self.current_file_path)) is not None
                action = menu.addAction(tr("Anime4K для этого сериала") if series else tr("Anime4K для этого видео"))
                action.setCheckable(True)
                action.setChecked(self._anime_wanted())
                action.triggered.connect(self._toggle_anime_for_series)
        menu.exec(pos)

    @staticmethod
    def _submenu(menu, title: str):
        sub = make_glass_menu(menu)  # такое же стеклянное, со скруглёнными углами
        sub.setTitle(title)
        menu.addMenu(sub)
        return sub

    def take_snapshot(self):
        """Сохранить текущий кадр в «Изображения\\Lucent» в исходном размере видео"""
        if not self.current_file_path:
            return
        frame = self.player.video_sink().videoFrame()
        image = frame.toImage() if frame.isValid() else None  # кадр не храним — сразу в картинку
        if image is None or image.isNull():
            self._show_video_message(tr("Нет кадра для снимка"))
            return
        folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)) / "Lucent"
        folder.mkdir(parents=True, exist_ok=True)
        seconds = self.player.get_position() // 1000
        stem = f"{display_name(self.current_file_path)} {seconds // 3600:02}-{seconds // 60 % 60:02}-{seconds % 60:02}"
        path, n = folder / f"{stem}.png", 2
        while path.exists():
            path, n = folder / f"{stem} ({n}).png", n + 1
        if image.save(str(path)):
            self._show_video_message(tr("Снимок сохранён: {}").format(path.name))
            self.last_snapshot = str(path)
        else:
            self._show_video_message(tr("Не удалось сохранить снимок"))

    def open_subtitle_file(self):
        if not self.current_file_path:
            return
        patterns = " ".join(f"*{ext}" for ext in SUBTITLE_EXTENSIONS)
        path, _ = QFileDialog.getOpenFileName(
            self, tr("Загрузить файл субтитров…"), self.last_folder if is_url(self.current_file_path) else str(Path(self.current_file_path).parent),
            tr("Субтитры ({})").format(patterns))
        if path:
            self._add_subtitle_file(path)

    def _add_subtitle_file(self, path: str):
        if not self.subtitles.add_file(path):
            QMessageBox.warning(self, tr("Ошибка"), tr("Не удалось прочитать субтитры:\n{}").format(path))

    def _switch_video_output(self, frame):
        """Перевести картинку в другое окно; на паузе показать в нём текущий кадр"""
        self.player.set_video_output(frame.video_output)
        self.ambient.set_sink(self.player.video_sink())
        self.anime_detector.set_sink(self.player.video_sink())
        if not self.player.is_playing():
            self.player.set_position(self.player.player.position())

    def enter_mini(self):
        if self._mini_active or not self.current_file_path:
            return
        # Запомнить до всего остального: при создании мини-плеера Qt на миг
        # перестаёт считать окно развёрнутым, и после возврата оно бы не развернулось
        self._main_was_maximized = self.isMaximized()
        self.exit_fullscreen()
        if self.mini is None:
            self._create_mini()
        self.mini.set_skip_seconds(self.settings.get("skip_seconds"))
        self.mini.set_duration(self.player.duration())
        self.mini.set_position(self.player.player.position())
        self.mini.set_play_button_state(self.player.is_playing())
        self._switch_video_output(self.mini.video)
        self.mini.open_at(self.settings.get("mini_x"), self.settings.get("mini_y"), self.settings.get("mini_width"))
        self.showMinimized()
        self._mini_active = True
        self._apply_ass()  # субтитры ASS — теперь в мини-плеере

    def exit_mini(self):
        if not self._mini_active:
            return
        self._mini_active = False
        self._save_mini_place()
        self.mini.close_window()
        self._switch_video_output(self.video_container)
        self.showMaximized() if self._main_was_maximized else self.showNormal()
        self.activateWindow()
        self._apply_ass()

    def _save_mini_place(self):
        self.settings.set("mini_x", self.mini.x())
        self.settings.set("mini_y", self.mini.y())
        self.settings.set("mini_width", self.mini.width())

    def _check_fullscreen_idle(self):
        pos = QCursor.pos()
        if pos != self._last_cursor_pos and not self.frameGeometry().contains(pos):
            # Мышь двигают на другом мониторе — к видео это не относится: панель не показываем
            self._last_cursor_pos = pos
        elif pos != self._last_cursor_pos:
            self._last_cursor_pos = pos
            self._idle_clock.restart()
            self._show_cursor()
            self.fs_controls.show_animated()
            return

        # Пока курсор над панелью — не прячем её
        if self.fs_controls.isVisible() and self.fs_controls.geometry().contains(pos):
            self._idle_clock.restart()
            return

        hide_seconds = self.settings.get("fullscreen_hide_seconds")
        if hide_seconds and self._idle_clock.elapsed() >= hide_seconds * 1000:
            self._hide_cursor()
            self.fs_controls.hide_animated()

    def _hide_cursor(self):
        if not self._cursor_hidden:
            QApplication.setOverrideCursor(Qt.CursorShape.BlankCursor)
            self._cursor_hidden = True

    def _show_cursor(self):
        if self._cursor_hidden:
            QApplication.restoreOverrideCursor()
            self._cursor_hidden = False

    # --- Окно: свой заголовок поверх настоящей рамки Windows ---

    def showEvent(self, event):
        super().showEvent(event)
        if not self._native_frame_ready:
            self._native_frame_ready = True
            restore_native_frame(self)
            self.media_controls.attach(int(self.winId()))  # окно уже настоящее — winId безопасен

    def nativeEvent(self, event_type, message):
        if IS_WINDOWS and event_type == b"windows_generic_MSG" and self._native_frame_ready:
            result = handle_native_event(self, self.title_bar, message)
            if result is not None:
                return result
        # Не super(): базовый nativeEvent ничего не делает, а его ответ (False, None)
        # в PyQt6 под Python 3.14 роняет приложение. (False, 0) — то же «не обработано».
        return False, 0

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == event.Type.WindowStateChange:
            self.title_bar.update_state()
            # Контур окна — только у обычного окна, как у системных
            self.root.outline = not (self.isMaximized() or self.video_fullscreen)
            self.root.update()
            # Главное окно открыли с панели задач — мини-плеер больше не нужен
            if self._mini_active and not self.isMinimized():
                QTimer.singleShot(0, self.exit_mini)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_F11, Qt.Key.Key_F):
            self.toggle_fullscreen()
        elif event.key() == Qt.Key.Key_Escape and self.video_fullscreen:
            self.toggle_fullscreen()
        else:
            super().keyPressEvent(event)

    # --- Видео ---

    def open_file(self):
        # «+» открывает папку-плейлист, а без неё — последнюю использованную
        folder = self.settings.get("playlist_folder")
        if not folder or not Path(folder).is_dir():
            folder = self.last_folder
        file_name, _ = QFileDialog.getOpenFileName(
            self, tr("Добавить видео"), folder,
            tr("Видео ({})").format(FILE_FILTER_PATTERNS)
        )
        if file_name:
            self.last_folder = str(Path(file_name).parent)
            self.load_video(file_name)

    def open_files(self, files: list):
        """Файлы снаружи (командная строка, «Открыть с помощью»): первый играет, остальные — в очередь"""
        files = [f for f in files if is_url(f) or (Path(f).is_file() and is_video(f))]
        for path in files:  # в очередь — в том же порядке, первый тоже на своё место
            self.playlist.add_video(path)
        if files:
            self.load_video(files[0])

    def open_external(self, files: list):
        """Повторный запуск Lucent: открыть его файлы здесь и показать окно"""
        self.open_files(files)
        self.bring_to_front()

    def bring_to_front(self):
        if self._mini_active:
            window = self.mini
        else:
            window = self
            if self.isMinimized():
                self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
            self.show()
        window.raise_()
        window.activateWindow()

    def open_url(self):
        """Видео по ссылке: прямой адрес файла или поток (HTTP, HLS .m3u8, RTSP).
        Если в буфере обмена ссылка — она уже вписана"""
        clipboard = QApplication.clipboard().text().strip()
        url, ok = QInputDialog.getText(self, tr("Открыть ссылку"), tr("Адрес видео или потока:"),
                                       text=clipboard if is_url(clipboard) else "")
        url = url.strip()
        if not ok or not url:
            return
        if not is_url(url):
            QMessageBox.warning(self, tr("Ошибка"), tr("Это не ссылка на видео:\n{}").format(url))
            return
        self.load_video(url)

    def load_video(self, file_path: str):
        file_path = media_key(file_path)
        self._hide_next_episode()  # открыли что-то — предложение следующей серии больше не нужно
        self._chapters = []
        self._next_dismissed = False
        self._credits_offered = False

        self._save_progress()
        if is_url(file_path):
            pass  # ссылку проверит сам плеер: не откроется — покажет ошибку
        elif not Path(file_path).is_file():
            QMessageBox.warning(self, tr("Ошибка"), tr("Не удалось загрузить видео:\n{}").format(file_path))
            return
        if not is_video(file_path):
            # В окне выбора можно вписать «*.*» и выбрать картинку — сюда она не пройдёт
            QMessageBox.warning(self, tr("Ошибка"), tr("Это не видео:\n{}").format(file_path))
            return

        # Место продолжения и текущий файл — ДО открытия: ffmpeg может сообщить
        # длительность прямо во время setSource, и update_duration должен их видеть
        self._pending_position = self._resume_position(file_path)
        self.current_file_path = file_path
        self._refresh_home()  # видео вместо «Продолжить просмотр»
        # Память видео: дорожки и скорость, выбранные в прошлый раз.
        # До открытия: дорожки Qt придут уже к новому видео
        audio_track, subtitle, speed = self.history.get_state(file_path)
        self.audio.load_video(file_path, audio_track, self.history.get_audio_file(file_path))
        self.subtitles.load_video(file_path, subtitle)
        if speed > 0:
            self._set_speed(speed)
        self._awaiting_start = True  # до первого сдвига позиции — «загружается»
        for frame in self._video_frames():
            frame.set_loading(True)
        self.player.load_video(file_path)
        if self.player.is_ready():
            self._update_loading()  # тот же файл ещё раз: Qt не шлёт статусов — он уже загружен
        self._start_anime_detection()
        self.seek_preview.set_source(None if is_url(file_path) else file_path)
        self._drop_deleted_folder_items()

        self.controls.update_track_info(file_path, 0)
        self.controls.cover.set_placeholder()
        self.media_controls.set_title(display_name(file_path), "Lucent")
        if not is_url(file_path):  # обложка по сети — лишняя загрузка; у ссылки — значок
            self.thumbnailer.request(file_path)
        self.playlist.add_video(file_path)
        self.playlist.select_video(file_path)

        # Тот же файл ещё раз (или длительность уже пришла): сигнала durationChanged
        # не будет — обновляем полосу и время сами
        if self.player.duration() > 0:
            self.update_duration(self.player.duration())

        self.player.play()
        self._set_play_state(True)

    def _on_ambient_palette(self, colors):
        # Последний кадр может прийти уже после остановки — фон тогда не трогаем
        if self.current_file_path:
            self.root.set_colors(colors)

    def _on_thumbnail_ready(self, path: str, image):
        if path == self.current_file_path:  # пока снимали кадр, могли открыть другое видео
            self.controls.cover.set_image(image)

    def _resume_position(self, file_path: str) -> int:
        """С какого места начать видео — по настройке «Продолжать с места остановки»"""
        mode = self.settings.get("resume")
        position = self.history.get_position(file_path)
        if mode == "never" or position < self.RESUME_MIN_MS:
            return 0
        if mode == "ask":
            answer = QMessageBox.question(
                self, "Lucent", tr("Продолжить с {}?\n\n{}").format(format_time(position), display_name(file_path))
            )
            if answer != QMessageBox.StandardButton.Yes:
                return 0
        return position

    def _on_video_finished(self):
        self._save_progress()  # досмотренное — в следующий раз с начала
        action = self.settings.get("on_end")
        if self._next_episode:
            return  # карточка уже идёт (с начала титров) — досчитает сама
        if action != "repeat" and self.settings.get("series_autoplay") and not self._next_dismissed:
            next_episode = find_next_episode(self.current_file_path, self.playlist.video_files)
            if next_episode:
                self._offer_next_episode(next_episode)
                return
        if action == "repeat":
            # Не прямо из сигнала «конец файла»: там Qt ещё останавливается и play() теряется
            QTimer.singleShot(0, self._restart)
        elif action == "next" and self.playlist.has_next(self.current_file_path):
            self.next_video()
        else:
            self._set_play_state(False)

    # --- Сериалы: «Следующая серия» с обратным отсчётом ---

    NEXT_EPISODE_MS = 5000

    def _offer_next_episode(self, path: str, playing: bool = False):
        """playing — предлагаем во время титров: видео продолжает идти"""
        self._next_episode = path
        heading = tr("Следующая серия")
        episode = parse_episode(Path(path).name)
        if episode:
            heading += "  ·  " + tr("Сезон {}, серия {}").format(*episode)
        for frame in self._video_frames():
            frame.show_next_episode(display_name(path), heading,
                                    self._next_watch_text(self.NEXT_EPISODE_MS), tr("Отмена"))
        self._next_clock.start()
        self._next_timer.start()
        if not playing:
            self._set_play_state(False)

    @staticmethod
    def _next_watch_text(left_ms: int) -> str:
        """«Смотреть сейчас · 5 с» — сколько осталось до автоматического переключения"""
        return tr("Смотреть сейчас · {} с").format(max(1, -(-left_ms // 1000)))

    def _tick_next_episode(self):
        elapsed = self._next_clock.elapsed()
        progress = min(1.0, elapsed / self.NEXT_EPISODE_MS)
        text = self._next_watch_text(self.NEXT_EPISODE_MS - elapsed)
        for frame in self._video_frames():
            frame.set_next_progress(progress, text)
        if progress >= 1.0:
            self._accept_next_episode()

    def _accept_next_episode(self):
        path = self._next_episode
        self._hide_next_episode()
        if path:
            self.playlist.add_video(path)
            self.load_video(path)

    def _cancel_next_episode(self):
        """«Отмена»: больше не предлагать у этого видео (и в конце тоже)"""
        self._next_dismissed = True
        self._hide_next_episode()

    def _hide_next_episode(self):
        self._next_timer.stop()
        self._next_episode = None
        for frame in self._video_frames():
            frame.hide_next_episode()

    # --- Главы: «Пропустить вступление», титры ---

    def _update_loading(self, status=None):
        """Индикатор загрузки: файл открывается, поток застрял или видео ещё не пошло.
        «Буферизация» сама по себе не признак: у потоков из сети Qt держит её всё время"""
        S = QMediaPlayer.MediaStatus
        status = self.player.player.mediaStatus() if status is None else status
        if status in (S.InvalidMedia, S.NoMedia, S.EndOfMedia, S.LoadedMedia, S.BufferedMedia):
            if status != S.LoadedMedia:
                self._awaiting_start = False
        waiting = self._awaiting_start and status not in (S.InvalidMedia, S.NoMedia, S.EndOfMedia)
        loading = bool(self.current_file_path) and (status in (S.LoadingMedia, S.StalledMedia) or waiting)
        for frame in self._video_frames():
            frame.set_loading(loading)

    def _load_chapters(self):
        """Новый файл загружен — прочитать его главы (Qt этого не умеет)"""
        path = self.current_file_path
        self._chapters = read_chapters(path, self.player.duration()) if path and not is_url(path) else []

    def _check_chapters(self, position: int):
        skip = intro_skip_target(self._chapters, position) if self._chapters else None
        text = tr("Пропустить вступление") if skip else ""
        for frame in self._video_frames():
            frame.set_skip_intro(text)
        # Начались титры — сразу предложить следующую серию, как Netflix
        credits = credits_start(self._chapters) if self._chapters else None
        if credits is not None and self._credits_offered and self._next_episode and position < credits - 1000:
            # Перемотали назад из титров — не переключать серию посреди просмотра
            self._credits_offered = False
            self._hide_next_episode()
            return
        if (credits is not None and position >= credits and not self._credits_offered and not self._next_episode
                and not self._next_dismissed and self.settings.get("series_autoplay")
                and self.settings.get("on_end") != "repeat" and self.player.is_playing()):
            self._credits_offered = True
            next_episode = find_next_episode(self.current_file_path, self.playlist.video_files)
            if next_episode:
                self._offer_next_episode(next_episode, playing=True)

    def _skip_intro(self):
        target = intro_skip_target(self._chapters, self.player.get_position())
        if target:
            self.player.set_position(target)

    def _restart(self):
        if self.current_file_path:
            self.player.set_position(0)
            self.player.play()

    def reload_video(self):
        if self.current_file_path:
            pos = self.player.get_position()
            if self.player.load_video(self.current_file_path):
                self.player.set_position(pos)
                self.player.play()

    def open_properties(self, path: str = ""):
        """Окно «Свойства»: заданное видео, иначе играющее, иначе выделенное в очереди"""
        path = path or self.current_file_path or self.playlist.current_video()
        if path and Path(path).is_file():
            PropertiesDialog(path, self).exec()

    def remove_from_queue(self, path: str):
        """Убрать видео из очереди (файл на диске не трогаем)"""
        path = media_key(path)
        if path == self.current_file_path:
            self._save_progress()  # место просмотра не теряется
            self.exit_mini()
            self.player.unload()  # иначе Play снова запустил бы убранное видео
            self.subtitles.unload()
            self.audio.unload()
            self.seek_preview.set_source(None)
            self.current_file_path = None
            self.media_controls.set_title("")
            self.ambient.reset()
            self.root.reset_colors()
            self._set_play_state(False)
            self.controls.update_track_info(None)
            self.controls.position_slider.setRange(0, 0)
            self.controls.update_time_display(0, 0)
            self.fs_controls.set_duration(0)
            self.fs_controls.set_position(0)
        self._folder_items.discard(path)
        self.playlist.remove_path(path)
        if self.current_file_path:
            self.playlist.select_video(self.current_file_path)  # подсветка — снова на играющем
        else:
            self._refresh_home()  # ничего не играет — «Продолжить просмотр»

    def play_selected_video(self, item):
        file_path = self.playlist.get_video_path(self.playlist.row(item))
        if file_path:
            self.load_video(file_path)

    def play_pause(self):
        if not self.current_file_path:
            return  # нечего играть: иначе кнопка покажет «паузу» над пустым окном
        if self.player.is_playing():
            self.player.pause()
            self._set_play_state(False)
        else:
            self.player.play()
            self._set_play_state(True)

    def next_video(self):
        file_path = self.playlist.next_video(self.current_file_path)
        if file_path:
            self.load_video(file_path)

    def prev_video(self):
        file_path = self.playlist.previous_video(self.current_file_path)
        if file_path:
            self.load_video(file_path)

    def _set_speed(self, speed: float):
        """Скорость из памяти видео: и плеер, и надпись на кнопке"""
        text = next((s for s in self.controls.SPEEDS if abs(float(s[:-1]) - speed) < 0.01), None)
        if text:
            self.controls.set_speed_text(text)
            self.player.set_speed(speed)

    def change_speed(self, text: str):
        try:
            speed = float(text.replace("x", ""))
            self.player.set_speed(speed)
        except ValueError:
            pass
        self._update_presence()

    def _update_presence(self):
        """Discord: что сейчас смотрим (поток в core/discord_presence.py сам решает, когда отправить)"""
        if not self.presence.available or not self.settings.get("discord_presence"):
            return
        if not self.current_file_path:
            self.presence.clear()
            return
        self.presence.show(self.current_file_path, self.player.is_playing(), self.player.get_position(),
                           self.player.duration(), self.player.player.playbackRate(),
                           {"episode": tr("Серия {}"), "season_episode": tr("Сезон {}, серия {}"),
                            "paused": tr("Пауза")})

    def update_position(self, position: int):
        if self._awaiting_start and position > 0 and self.player.is_playing():
            self._awaiting_start = False  # видео пошло
            self._update_loading()
        self._check_chapters(position)
        slider = self.controls.position_slider
        slider.sync(position)
        # Время — по ручке: пока её тянут, видно, куда будет перемотка
        self.controls.update_time_display(slider.value(), self.player.duration())
        self.fs_controls.set_position(position)
        if self.mini:
            self.mini.set_position(position)
        # Перемотка — в Discord новое «осталось»
        if abs(position - self._presence_position) > 3000:
            self._update_presence()
        self._presence_position = position

    def update_duration(self, duration: int):
        self.controls.position_slider.setRange(0, max(duration, 0))
        self.fs_controls.set_duration(duration)
        if self.mini:
            self.mini.set_duration(duration)
        if self.current_file_path and duration > 0:
            self.controls.update_track_info(self.current_file_path, duration)
            self._apply_pending_position()
            self._update_presence()

    def _apply_pending_position(self):
        """Перейти к месту остановки. Длительность приходит, пока файл ещё
        загружается (LoadingMedia), — тогда setPosition молча игнорируется;
        а «загружено» сразу после смены файла относится ещё к прежнему (см. media_ready)."""
        if self._pending_position > 0 and self.current_file_path and self.player.is_ready():
            self.player.set_position(self._pending_position)
            self._pending_position = 0

    def on_media_state_changed(self, is_playing: bool):
        self._set_play_state(is_playing)

    def _set_play_state(self, is_playing: bool):
        # Пока идёт видео, Windows не гасит экран и не засыпает (мышь при просмотре не двигают)
        keep_awake.set_active(is_playing and bool(self.current_file_path))
        self.controls.set_play_button_state(is_playing)
        self.fs_controls.set_play_button_state(is_playing)
        if self.mini:
            self.mini.set_play_button_state(is_playing)
        if self.current_file_path:
            self.media_controls.set_status(media_controls.STATUS_PLAYING if is_playing
                                           else media_controls.STATUS_PAUSED)
        else:
            self.media_controls.set_status(media_controls.STATUS_CLOSED)
        self._update_presence()

    def _on_media_button(self, button: int):
        """Медиакнопка клавиатуры/наушников или кнопка во всплывающей панели Windows"""
        if button == media_controls.PLAY and not self.player.is_playing():
            self.play_pause()
        elif button == media_controls.PAUSE and self.player.is_playing():
            self.play_pause()
        elif button == media_controls.NEXT:
            self.next_video()
        elif button == media_controls.PREVIOUS:
            self.prev_video()

    def handle_player_error(self, error_message: str):
        logs.log.warning("Плеер: %s — %s", error_message, self.current_file_path)
        # Плеер уже остановлен, а сигнала о смене состояния может не быть
        self._set_play_state(False)
        QMessageBox.critical(self, tr("Ошибка плеера"), error_message)

    def _save_progress(self):
        """Запомнить место остановки; досмотренное видео — с начала"""
        if not self.current_file_path or self.player.duration() <= 0:
            return
        finished = self.player.player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia
        position = 0 if finished else self.player.get_position()
        self.history.save_video(self.current_file_path, position)
        self.history.save_state(self.current_file_path, self.audio.state(), self.subtitles.state(),
                                self.player.player.playbackRate(), self.player.duration())
        self.history.save_audio_file(self.current_file_path, self.audio.file_state())

    def _autosave_position(self):
        self._save_progress()

    def closeEvent(self, event):
        keep_awake.set_active(False)
        self.presence.clear()
        if self._mini_active:
            self._save_mini_place()
        if self.mini:
            self.mini.close_window()
        self.autosave_timer.stop()
        self._idle_timer.stop()
        self.fs_controls.hide_now()
        self.seek_preview.hide_preview()
        self.seek_preview.set_source(None)
        self._show_cursor()

        self._save_progress()
        self._save_queue()

        # Без звука сохраняем громкость «до выключения», а не ноль
        controls = self.controls
        volume = controls._volume_before_mute if controls._muted else controls.volume_slider.value()
        self.settings.set("volume", volume)

        self.history.close()
        event.accept()