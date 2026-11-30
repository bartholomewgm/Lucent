"""
Звуковые дорожки видео: дубляж, многоголоска, оригинал. Как в VLC: список
в меню, переключение по кругу (клавиша B), предпочитаемый язык запоминается —
у следующего фильма сразу включится дорожка на нём.
"""

from PyQt6.QtCore import QObject, pyqtSignal

from core.i18n import tr
from core.tracks import track_info


class AudioTracks(QObject):
    tracks_changed = pyqtSignal()
    message = pyqtSignal(str)  # короткая надпись поверх видео

    def __init__(self, player, settings, parent=None):
        super().__init__(parent)
        self._qp = player.player
        self._settings = settings
        self._player = player
        self._qp.tracksChanged.connect(self._refresh)
        player.media_ready.connect(self._refresh)
        self._tracks = []  # [(номер дорожки Qt, подпись, язык)]
        self._video = None
        self._remembered = -1
        self._default_done = False

    def load_video(self, path: str, remembered: int = -1):
        """remembered — дорожка, выбранная у этого видео в прошлый раз (-1 — не выбирали)"""
        self._video = path
        self._remembered = remembered
        self._default_done = False
        self._tracks = []
        self.tracks_changed.emit()

    def unload(self):
        self._video = None
        self._tracks = []
        self.tracks_changed.emit()

    def _refresh(self):
        # Пока новый файл не загружен, дорожки у Qt ещё от прежнего
        if not self._video or not self._player.is_ready():
            return
        tracks = [(index, *track_info(meta, index)) for index, meta in enumerate(self._qp.audioTracks())]
        if tracks != self._tracks:
            self._tracks = tracks
            self.tracks_changed.emit()
        if not self._default_done and tracks:
            self._default_done = True
            self._choose_default()

    def _choose_default(self):
        """Своё видео — как в прошлый раз; иначе дорожка на любимом языке, если есть.
        Иначе — та, что в файле помечена основной (её Qt включает сам)"""
        indexes = [index for index, _label, _code in self._tracks]
        if self._remembered in indexes:
            if self._remembered != self.active:
                self._qp.setActiveAudioTrack(self._remembered)
                self.tracks_changed.emit()
            return
        wanted = self._settings.get("audio_language")
        current = next((code for index, _label, code in self._tracks if index == self.active), "")
        if wanted and current != wanted:
            for index, _label, code in self._tracks:
                if code == wanted:
                    self._qp.setActiveAudioTrack(index)
                    self.tracks_changed.emit()
                    return

    # ----- выбор -----

    @property
    def active(self) -> int:
        return self._qp.activeAudioTrack()

    def count(self) -> int:
        return len(self._tracks)

    def tracks(self) -> list:
        """[(номер, подпись)]"""
        return [(index, label) for index, label, _code in self._tracks]

    def select(self, index: int, remember: bool = True):
        if index == self.active:
            return
        self._qp.setActiveAudioTrack(index)
        if remember:
            code = next((code for i, _label, code in self._tracks if i == index), "")
            if code:
                self._settings.set("audio_language", code)
        self.tracks_changed.emit()

    def cycle(self):
        """Следующая звуковая дорожка по кругу"""
        if len(self._tracks) < 2:
            self.message.emit(tr("Звуковая дорожка одна"))
            return
        indexes = [index for index, _label, _code in self._tracks]
        position = indexes.index(self.active) if self.active in indexes else -1
        index = indexes[(position + 1) % len(indexes)]
        self.select(index)
        self.message.emit(tr("Звук: {}").format(dict(self.tracks())[index]))

    def state(self) -> int:
        """Для памяти видео: номер выбранной дорожки"""
        return self.active if self._video and len(self._tracks) > 1 else -1
