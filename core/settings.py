"""
Настройки плеера: хранятся в INI-файле профиля пользователя
(%APPDATA%\\Lucent\\Lucent.ini) и переживают перезапуск
"""

from PyQt6.QtCore import QObject, QSettings, pyqtSignal


SUBTITLE_STYLE_KEYS = ("subtitle_scale", "subtitle_color", "subtitle_bold", "subtitle_bg_opacity",
                       "subtitle_outline", "subtitle_position")


class Settings(QObject):
    """Типизированная обёртка над QSettings с сигналом об изменении"""

    changed = pyqtSignal(str, object)  # ключ, новое значение

    # Значения по умолчанию: тип значения задаёт тип при чтении
    DEFAULTS = {
        "resume": "always",          # always | ask | never
        "skip_seconds": 10,          # шаг кнопок ↺/↻
        "on_end": "stop",            # stop | next | repeat
        "remember_volume": True,
        "volume": 50,
        "fullscreen_hide_seconds": 3,  # 0 — не прятать
        "language": "ru",            # ru | en (см. core/i18n.py)
        "theme": "gradient",         # gradient | dark | light (см. ui/styles.py)
        "ambient_background": True,  # фон под цвета видео
        "aspect_mode": "auto",       # формат картинки (см. ui/video_frame.py)
        "playlist_folder": "",       # пусто — очередь собирается вручную
        "watch_folder": True,        # подхватывать новые видео из папки-плейлиста
        "folder_sort": "name",       # name | date
        "mini_x": -100000,           # место мини-плеера; за экраном — поставить в угол
        "mini_y": -100000,
        "mini_width": 420,
        "series_autoplay": True,     # конец серии — «Следующая серия» с отсчётом
        "click_to_pause": True,      # клик по видео — пауза/воспроизведение
        "remember_queue": True,      # очередь, собранная вручную, — та же после перезапуска
        "queue": [],                 # она сама (пути и ссылки)
        "check_updates": True,       # раз в день смотреть новый релиз на GitHub
        "skipped_version": "",       # «Пропустить эту версию»
        "resume_after_update": "",   # видео, которое смотрели перед обновлением из приложения
        "send_reports": True,        # после падения — отчёт в Sentry (core/report.py)
        "last_update_check": 0,      # когда проверяли (секунды с 1970)
        "subtitles_enabled": True,   # выключали субтитры — у следующего видео тоже выключены
        "subtitle_language": "",     # язык последней выбранной дорожки (ru, en…)
        "audio_language": "",        # язык последней выбранной звуковой дорожки
        "subtitle_autoload": True,   # подключать «Фильм.srt» рядом с «Фильм.mkv»
        # Вид субтитров (текстовых; у .ass через libass — своё оформление). Сброс — SUBTITLE_STYLE_KEYS
        "subtitle_scale": 100,       # размер текста, 50…200 %
        "subtitle_color": "#ffffff", # цвет букв
        "subtitle_bold": False,      # жирный шрифт
        "subtitle_bg_opacity": 70,   # тёмная подложка: непрозрачность 0…100 % (0 — без неё)
        "subtitle_outline": False,   # чёрная обводка букв (без подложки — всегда)
        "subtitle_position": 6,      # высота над нижним краем кадра, % его высоты
        "sharpness_level": 0,        # резкость 0…100 %, 0 — выкл (ui/shaders/enhance.frag)
        "deband": False,             # сглаживать полосы на градиентах
        "settings_width": 0,         # размер окна настроек (0 — по умолчанию)
        "settings_height": 0,
        "discord_presence": False,   # показывать в Discord, что смотрю (core/discord_presence.py)
        "fsr": False,                # AMD FSR — увеличение видео меньше экрана (ui/shaders/enhance.frag)
        "color_brightness": 0,       # цвет: −50…50, 0 — как есть
        "color_contrast": 0,
        "color_saturation": 0,
        "color_gamma": 0,
        "hotkeys": [],               # свои горячие клавиши: "id=Клавиша1|Клавиша2" (core/hotkeys.py)
        "anime4k_mode": "off",       # off | auto | always — Anime4K (ui/Anime4K.qml, core/anime_detect.py)
        "anime4k_series": [],        # выбор в меню видео: "on:<сериал>" / "off:<сериал>" (series_key)
    }

    def __init__(self, parent=None):
        super().__init__(parent)
        self._store = QSettings(
            QSettings.Format.IniFormat, QSettings.Scope.UserScope, "Lucent", "Lucent"
        )
        self._migrate()

    def _migrate(self):
        """Старые настройки субтитров (до 1.8): мелкий/средний/крупный и подложка вкл/выкл"""
        store = self._store
        if store.contains("subtitle_size"):
            scale = {"small": 78, "large": 130}.get(str(store.value("subtitle_size")), 100)
            if not store.contains("subtitle_scale"):
                store.setValue("subtitle_scale", scale)
            store.remove("subtitle_size")
        if store.contains("subtitle_background"):
            if str(store.value("subtitle_background")).lower() == "false" and not store.contains("subtitle_bg_opacity"):
                store.setValue("subtitle_bg_opacity", 0)
            store.remove("subtitle_background")

    def reset(self, keys):
        """Вернуть значения по умолчанию (каждое изменение — через changed)"""
        for key in keys:
            self.set(key, self.DEFAULTS[key])

    def get(self, key: str):
        default = self.DEFAULTS[key]
        return self._store.value(key, default, type=type(default))

    def set(self, key: str, value):
        if self.get(key) == value:
            return
        self._store.setValue(key, value)
        self.changed.emit(key, value)
