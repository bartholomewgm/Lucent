"""
Модуль видеоплеера (движок)
Обёртка над QMediaPlayer
"""

from pathlib import Path

from PyQt6.QtCore import QTimer, QUrl, pyqtSignal, QObject
from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
from core.i18n import tr
from core.media_formats import is_url


class VideoPlayer(QObject):
    """Обёртка над QMediaPlayer"""

    # Сигналы для связи с UI
    media_state_changed = pyqtSignal(bool)
    error_occurred = pyqtSignal(str)
    position_changed = pyqtSignal(int)
    duration_changed = pyqtSignal(int)
    finished = pyqtSignal()  # видео доиграло до конца
    # Новый файл загружен — можно переходить к месту остановки и выбирать дорожки.
    # Не mediaStatusChanged: сразу после setSource Qt присылает «загружено» ещё
    # от прежнего файла, и перемотка/дорожка применились бы к нему и пропали
    media_ready = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)

        # ========== ПЛЕЕР ==========
        self.player = QMediaPlayer()
        self.audio = QAudioOutput()
        self.player.setAudioOutput(self.audio)

        self.audio.setVolume(0.5)
        self._volume = 0.5
        # Озвучка отдельным файлом (core/external_audio.py): громкость — ей, звук видео — молчит
        self._external_output = None
        self._phase = "idle"  # idle → waiting (setSource) → loading → ready

        # ========== ПОДКЛЮЧЕНИЕ СИГНАЛОВ ==========
        # ВАЖНО: подключаем сигналы QMediaPlayer к нашим слотам-обработчикам
        self.player.playbackStateChanged.connect(self._on_playback_state_changed)
        self.player.errorOccurred.connect(self._on_error)
        
        # НЕ ПОДКЛЮЧАЕМ НАПРЯМУЮ! Используем промежуточные методы
        self.player.positionChanged.connect(self._on_position_changed)
        self.player.durationChanged.connect(self._on_duration_changed)
        self.player.mediaStatusChanged.connect(self._on_media_status_changed)

    def set_video_output(self, output: QObject):
        """Куда выводить картинку (VideoOutput из ui/video.qml)"""
        self.player.setVideoOutput(output)

    def video_sink(self):
        return self.player.videoSink()

    # ========== ЗАГРУЗКА ==========

    def load_video(self, file_path: str) -> bool:
        """Загружает видео: файл на диске или ссылку (http, https, rtsp…)"""
        try:
            if is_url(file_path):
                url = QUrl(file_path)
            elif not Path(file_path).is_file():
                self.error_occurred.emit(tr("Файл не найден: {}").format(file_path))
                return False
            else:
                url = QUrl.fromLocalFile(file_path)
            if self.player.source() == url and self._phase == "ready":
                # Тот же файл ещё раз: Qt его не перезагружает и статусов не шлёт
                QTimer.singleShot(0, self.media_ready.emit)
            else:
                self._phase = "waiting"  # до setSource: Qt может сменить статус прямо в нём
            self.player.setSource(url)
            return True
        except Exception as e:
            self.error_occurred.emit(tr("Ошибка загрузки: {}").format(e))
            return False

    # ========== УПРАВЛЕНИЕ ==========

    def play(self):
        self.player.play()

    def pause(self):
        self.player.pause()

    def stop(self):
        self.player.stop()

    def unload(self):
        """Остановить и забыть файл"""
        self.player.stop()
        self.player.setSource(QUrl())

    def is_playing(self) -> bool:
        return self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    # ========== ПОЗИЦИЯ ==========

    def set_position(self, position: int):
        self.player.setPosition(position)

    def get_position(self) -> int:
        return self.player.position()
    
    def position(self) -> int:
        return self.player.position()

    def duration(self) -> int:
        return self.player.duration()

    # ========== ГРОМКОСТЬ ==========

    def set_volume(self, value: int):
        self._volume = max(0.0, min(1.0, value / 100))
        self._apply_volume()

    def route_audio(self, output):
        """Чей звук слышно: output — плеер внешней озвучки; None — звук самого видео"""
        self._external_output = output
        self._apply_volume()

    def _apply_volume(self):
        if self._external_output is not None:
            self.audio.setVolume(0.0)
            self._external_output.setVolume(self._volume)
        else:
            self.audio.setVolume(self._volume)

    # ========== СКОРОСТЬ ==========

    def set_speed(self, speed: float):
        self.player.setPlaybackRate(speed)

    # ========== ПЕРЕМОТКА ==========

    def forward(self, milliseconds: int = 5000):
        new_pos = self.player.position() + milliseconds
        self.player.setPosition(min(new_pos, self.player.duration()))

    def backward(self, milliseconds: int = 5000):
        new_pos = self.player.position() - milliseconds
        self.player.setPosition(max(0, new_pos))

    # ========== ВНУТРЕННИЕ ОБРАБОТЧИКИ ==========

    def _on_playback_state_changed(self, state):
        """Обработчик изменения состояния воспроизведения"""
        is_playing = (state == QMediaPlayer.PlaybackState.PlayingState)
        self.media_state_changed.emit(is_playing)
    
    def _on_error(self, error, error_string):
        """Обработчик ошибок QMediaPlayer"""
        self.error_occurred.emit(tr("Ошибка: {}").format(error_string))
    
    def _on_position_changed(self, position):
        """Прокси-обработчик для позиции"""
        self.position_changed.emit(position)
    
    def is_ready(self) -> bool:
        """Новый файл загружен (см. media_ready)"""
        return self._phase == "ready"

    def _on_media_status_changed(self, status):
        S = QMediaPlayer.MediaStatus
        if status == S.LoadingMedia and self._phase == "waiting":
            self._phase = "loading"
        elif status in (S.LoadedMedia, S.BufferingMedia, S.BufferedMedia) and self._phase == "loading":
            self._phase = "ready"
            self.media_ready.emit()
        elif status in (S.InvalidMedia, S.NoMedia):
            self._phase = "idle"
        if status == S.EndOfMedia:
            self.finished.emit()

    def _on_duration_changed(self, duration):
        """Прокси-обработчик для длительности"""
        self.duration_changed.emit(duration)