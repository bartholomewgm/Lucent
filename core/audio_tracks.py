"""
Звуковые дорожки видео: дубляж, многоголоска, оригинал. Как в VLC: список
в меню, переключение по кругу (клавиша B), предпочитаемый язык запоминается —
у следующего фильма сразу включится дорожка на нём.

Кроме встроенных — озвучка отдельным файлом (core/external_audio.py): найденная рядом
с видео или открытая вручную. В списке у неё номера от EXTERNAL и дальше.
"""

from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal

from core.external_audio import ExternalAudio, audio_label, audio_language, find_sidecar_audio, is_audio_file
from core.i18n import tr
from core.media_formats import is_url
from core.tracks import track_info

EXTERNAL = 1000  # номера внешней озвучки в списке: EXTERNAL + порядковый номер файла


class AudioTracks(QObject):
    tracks_changed = pyqtSignal()
    message = pyqtSignal(str)  # короткая надпись поверх видео

    def __init__(self, player, settings, parent=None):
        super().__init__(parent)
        self._qp = player.player
        self._settings = settings
        self._player = player
        self.external = ExternalAudio(player, self)
        self.external.failed.connect(self._on_external_failed)
        self._qp.tracksChanged.connect(self._refresh)
        player.media_ready.connect(self._refresh)
        self._tracks = []  # [(номер дорожки Qt, подпись, язык)]
        self._files = []   # озвучка отдельными файлами: [Path]
        self._video = None
        self._remembered = -1
        self._remembered_file = ""
        self._default_done = False

    def load_video(self, path: str, remembered: int = -1, remembered_file: str = ""):
        """remembered — встроенная дорожка, выбранная у этого видео в прошлый раз (-1 — не выбирали);
        remembered_file — выбранный тогда файл озвучки"""
        self.external.set_file(None)
        self._video = path
        self._remembered = remembered
        self._remembered_file = remembered_file
        self._default_done = False
        self._tracks = []
        self._files = [] if is_url(path) else find_sidecar_audio(path)
        if remembered_file and Path(remembered_file).is_file() and Path(remembered_file) not in self._files:
            self._files.append(Path(remembered_file))  # открывали вручную из другой папки
        self.tracks_changed.emit()

    def unload(self):
        self.external.set_file(None)
        self._video = None
        self._tracks = []
        self._files = []
        self.tracks_changed.emit()

    def _refresh(self):
        # Пока новый файл не загружен, дорожки у Qt ещё от прежнего
        if not self._video or not self._player.is_ready():
            return
        tracks = [(index, *track_info(meta, index)) for index, meta in enumerate(self._qp.audioTracks())]
        if tracks != self._tracks:
            self._tracks = tracks
            self.tracks_changed.emit()
        # Видео без встроенных дорожек всё равно может получить озвучку файлом
        if not self._default_done and (tracks or self._files):
            self._default_done = True
            self._choose_default()

    def _file_language(self, path) -> str:
        return audio_language(self._video, path) if self._video else ""

    def _choose_default(self):
        """Своё видео — как в прошлый раз; иначе дорожка на любимом языке, если есть
        (встроенная или файлом рядом). Иначе — та, что в файле помечена основной"""
        files = [str(p) for p in self._files]
        if self._remembered_file in files:
            self.select(EXTERNAL + files.index(self._remembered_file), remember=False)
            return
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
            for k, path in enumerate(self._files):
                if self._file_language(path) == wanted:
                    self.select(EXTERNAL + k, remember=False)
                    self.message.emit(tr("Озвучка: {}").format(audio_label(self._video, path)))
                    return

    # ----- выбор -----

    @property
    def active(self) -> int:
        if self.external.active:
            return EXTERNAL + self._files.index(Path(self.external.path))
        return self._qp.activeAudioTrack()

    def languages(self) -> list:
        """Языки встроенных дорожек (ru, ja…) — по ним MainWindow узнаёт аниме"""
        return [code for _index, _label, code in self._tracks]

    def count(self) -> int:
        return len(self._tracks) + len(self._files)

    def tracks(self) -> list:
        """[(номер, подпись)]: встроенные дорожки, потом озвучка файлами"""
        embedded = [(index, label) for index, label, _code in self._tracks]
        files = [(EXTERNAL + k, audio_label(self._video, p)) for k, p in enumerate(self._files)]
        return embedded + files

    def select(self, index: int, remember: bool = True):
        if index == self.active:
            return
        if index >= EXTERNAL:
            path = self._files[index - EXTERNAL]
            self.external.set_file(path)
            code = self._file_language(path)
        else:
            self.external.set_file(None)
            self._qp.setActiveAudioTrack(index)
            code = next((code for i, _label, code in self._tracks if i == index), "")
        if remember and code:
            self._settings.set("audio_language", code)
        self.tracks_changed.emit()

    def add_file(self, path: str) -> bool:
        """Озвучка, открытая вручную: в список и сразу включить"""
        if not self._video or not is_audio_file(path) or not Path(path).is_file():
            return False
        p = Path(path)
        if p not in self._files:
            self._files.append(p)
        self.select(EXTERNAL + self._files.index(p))
        self.message.emit(tr("Озвучка: {}").format(audio_label(self._video, p)))
        return True

    def _on_external_failed(self, text: str):
        path = self.external.path
        self.external.set_file(None)
        if path is not None and Path(path) in self._files:
            self._files.remove(Path(path))
        self.tracks_changed.emit()
        self.message.emit(tr("Не удалось открыть озвучку"))

    def cycle(self):
        """Следующая звуковая дорожка по кругу"""
        if self.count() < 2:
            self.message.emit(tr("Звуковая дорожка одна"))
            return
        indexes = [index for index, _label in self.tracks()]
        position = indexes.index(self.active) if self.active in indexes else -1
        index = indexes[(position + 1) % len(indexes)]
        self.select(index)
        self.message.emit(tr("Звук: {}").format(dict(self.tracks())[index]))

    def state(self) -> int:
        """Для памяти видео: номер выбранной встроенной дорожки"""
        if not self._video or self.external.active:
            return -1
        return self.active if len(self._tracks) > 1 else -1

    def file_state(self) -> str:
        """Для памяти видео: выбранный файл озвучки (пусто — встроенная дорожка)"""
        return str(self.external.path) if self._video and self.external.active else ""
