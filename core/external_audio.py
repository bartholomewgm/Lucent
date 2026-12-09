"""
Озвучка отдельным файлом: «Серия 01.mka» рядом с «Серия 01.mkv», «RUS Sound/AniLibria/Серия 01.mka».

Qt не умеет добавить к видео звуковую дорожку из другого файла, поэтому звук играет второй,
скрытый QMediaPlayer, а звук самого видео глушится (VideoPlayer.route_audio). Второй плеер
следует за видео: запуск/пауза, скорость, перемотка — сразу; а раз в 250 мс сверяет время
и, если разошлись больше чем на SYNC_MS, подтягивает звук к картинке.
"""

import re
from pathlib import Path

from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtSignal
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer

from core.subtitles import LANGUAGE_WORDS

AUDIO_EXTENSIONS = (".mka", ".ac3", ".eac3", ".dts", ".thd", ".aac", ".m4a", ".mp3",
                    ".flac", ".opus", ".ogg", ".oga", ".wav", ".mp2")
# Папки с озвучкой у релизов: «RUS Sound», «Audio», «Озвучка», «Sound [AniLibria]»…
_AUDIO_FOLDER = re.compile(r"sound|audio|озвуч|звук|voice|dub|rus|eng|ukr", re.IGNORECASE)
SYNC_MS = 100        # расхождение звука и картинки, после которого звук подтягиваем
JUMP_MS = 1000       # скачок позиции видео больше этого — перемотка, звук переставляем сразу


def is_audio_file(path) -> bool:
    return Path(str(path)).suffix.lower() in AUDIO_EXTENSIONS


def _matches(stem: str, name: str) -> bool:
    """«Серия 01» ↔ «Серия 01», «Серия 01.rus», «Серия 01 [AniDub]»"""
    stem, name = stem.lower(), name.lower()
    return name == stem or (name.startswith(stem) and name[len(stem)] in " ._-[(")


def find_sidecar_audio(video_path) -> list:
    """Файлы озвучки к видео: рядом с ним и в папках вроде «RUS Sound» (и их подпапках —
    по студии озвучки). Подходит файл с тем же именем, что у видео, или начинающийся с него."""
    video = Path(video_path)
    folders = [video.parent]
    try:
        for d in video.parent.iterdir():
            if d.is_dir() and _AUDIO_FOLDER.search(d.name):
                folders.append(d)
                folders += [sub for sub in d.iterdir() if sub.is_dir()]
    except OSError:
        pass
    found = []
    for folder in folders:
        try:
            entries = list(folder.iterdir())
        except OSError:
            continue
        for entry in entries:
            if is_audio_file(entry) and entry.is_file() and _matches(video.stem, entry.stem):
                found.append(entry)
    found.sort(key=lambda p: (p.parent != video.parent, str(p).lower()))
    return found


def audio_language(video_path, audio_path) -> str:
    """Язык озвучки по имени файла и папок («RUS Sound» → ru); пусто — не понятно"""
    video, audio = Path(video_path), Path(audio_path)
    parts = [audio.stem[len(video.stem):] if audio.stem.lower().startswith(video.stem.lower()) else audio.stem]
    folder = audio.parent
    while folder != video.parent and folder != folder.parent:
        parts.append(folder.name)
        folder = folder.parent
    for part in parts:
        for word in re.split(r"[.\s_\-\[\]()]+", part.lower()):
            if word in LANGUAGE_WORDS:
                return LANGUAGE_WORDS[word]
    return ""


def audio_label(video_path, audio_path) -> str:
    """Подпись в меню: папки и то, что в имени после имени видео («RUS Sound / AniLibria»)"""
    video, audio = Path(video_path), Path(audio_path)
    bits = []
    try:
        rel = audio.parent.relative_to(video.parent)
        bits += [p for p in rel.parts if p not in (".", "")]
    except ValueError:
        bits.append(audio.parent.name)
    extra = audio.stem[len(video.stem):] if audio.stem.lower().startswith(video.stem.lower()) else audio.stem
    extra = extra.strip(" ._-[]()")
    if extra:
        bits.append(extra)
    name = " / ".join(bits) if bits else audio.suffix.lstrip(".").upper()
    return f"{name} ({audio.suffix.lstrip('.').lower()})"


class ExternalAudio(QObject):
    """Второй плеер — только звук из отдельного файла, синхронно с видео"""

    failed = pyqtSignal(str)   # файл не открылся

    def __init__(self, video_player, parent=None):
        super().__init__(parent)
        self._video = video_player
        self._main = video_player.player
        self.player = QMediaPlayer(self)
        self.output = QAudioOutput(self)
        self.player.setAudioOutput(self.output)
        self.path = None
        self._loaded = False  # файл озвучки загрузился и уже поставлен на место видео
        self._last_main = 0
        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._sync)
        self._main.playbackStateChanged.connect(self._follow_state)
        self._main.playbackRateChanged.connect(self.player.setPlaybackRate)
        self._main.positionChanged.connect(self._on_main_position)
        self.player.mediaStatusChanged.connect(self._on_status)
        self.player.errorOccurred.connect(lambda _e, text: self.failed.emit(text))

    @property
    def active(self) -> bool:
        return self.path is not None

    def set_file(self, path):
        """Играть звук из файла path; None — снова звук самого видео"""
        if path == self.path:
            return
        self.path = path
        self._loaded = False
        if path is None:
            self._timer.stop()
            self.player.stop()
            self.player.setSource(QUrl())
            self._video.route_audio(None)
            return
        self._video.route_audio(self.output)
        self.player.setPlaybackRate(self._main.playbackRate())
        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self._timer.start()

    def _on_status(self, status):
        S = QMediaPlayer.MediaStatus
        # Только при первой загрузке: после каждой перемотки Qt снова сообщает Loaded/Buffered,
        # и перемотка отсюда давала петлю — сотни перемоток в секунду, звук «рябил»
        if status in (S.LoadedMedia, S.BufferedMedia) and self.active and not self._loaded:
            self._loaded = True
            # До загрузки setPosition не действует — ставим на место видео сейчас
            self.player.setPosition(self._main.position())
            self._follow_state(self._main.playbackState())

    def _follow_state(self, state):
        if not self.active:
            return
        P = QMediaPlayer.PlaybackState
        if state == P.PlayingState:
            self.player.setPosition(self._main.position())
            self.player.play()
        elif state == P.PausedState:
            self.player.pause()
            self.player.setPosition(self._main.position())
        else:
            self.player.stop()

    def _on_main_position(self, position: int):
        # Перемотка видео — звук сразу туда же, не ждём сверки
        if self.active and abs(position - self._last_main) > JUMP_MS:
            self.player.setPosition(position)
        self._last_main = position

    def _sync(self):
        if not self.active:
            return
        main_playing = self._main.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        if main_playing and self.player.playbackState() != QMediaPlayer.PlaybackState.PlayingState:
            if self.player.position() < max(0, self.player.duration() - 200):  # не за концом звука
                self.player.play()
        drift = self.player.position() - self._main.position()
        if abs(drift) > SYNC_MS and self.player.duration() > 0:
            self.player.setPosition(self._main.position())

    def drift(self) -> int:
        """Насколько звук сейчас отстаёт (−) или спешит (+), мс — для тестов"""
        return self.player.position() - self._main.position()
