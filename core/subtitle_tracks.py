"""
Дорожки субтитров текущего видео: встроенные в файл (их читает Qt) и внешние
файлы (.srt, .ass, .vtt — см. core/subtitles.py). Как в VLC: файлы рядом с видео
подключаются сами, можно добавить свой файл, переключать дорожки и сдвигать
субтитры по времени.

Текст реплики уходит сигналом text_changed (стилизованный текст Qt Quick) —
показывает его VideoFrame поверх картинки, со своим размером и подложкой.
Файлы .ass/.ssa, если есть libass (core/libass.py), рисуются ею как задумано — со
шрифтами, положением и анимацией: тогда вместо текста — сигнал ass_changed(путь).
Встроенные в MKV дорожки ASS тоже: core/mkv_subs.py достаёт их в фоне в файл .ass
(со шрифтами из вложений), а пока он готовится — простой текст от Qt.
"""

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from core import libass, mkv_subs
from core.i18n import tr
from core.subtitles import SubtitleFile, find_sidecar_subtitles, language_of, to_styled_text
from core.media_formats import is_url
from core.tracks import track_info

EMBEDDED, FILE = "embedded", "file"


def _signs_only(label: str) -> bool:
    """Дорожка только с надписями (вывески, титры песен) — не для всего диалога"""
    low = label.lower()
    return any(word in low for word in ("sign", "надпис", "напис", "forced", "форс"))


class SubtitleTracks(QObject):
    text_changed = pyqtSignal(str)   # текст для показа; "" — ничего
    ass_changed = pyqtSignal(object)  # файл .ass/.ssa для libass; None — libass не нужна
    tracks_changed = pyqtSignal()    # список дорожек или выбранная дорожка
    message = pyqtSignal(str)        # короткая надпись поверх видео

    DELAY_STEP_MS = 50
    TICK_MS = 40  # как часто сверять субтитры из файла с позицией видео

    def __init__(self, player, settings, parent=None):
        super().__init__(parent)
        self._player = player
        self._qp = player.player
        self._settings = settings
        self._qp.tracksChanged.connect(self._refresh_embedded)
        player.media_ready.connect(self._refresh_embedded)
        player.position_changed.connect(self._on_position)
        self._last_position = 0
        self._timer = QTimer(self)
        self._timer.setInterval(self.TICK_MS)
        self._timer.timeout.connect(self._update_file_text)
        self._extractor = mkv_subs.MkvAssExtractor(self)
        self._extractor.ready.connect(self._on_mkv_ass_ready)
        self._reset()

    def _reset(self):
        self.video = None
        self._embedded = []   # [(номер дорожки Qt, подпись, язык)]
        self._mkv = []        # дорожки субтитров MKV по порядку (для ASS через libass)
        self._files = []      # [SubtitleFile]
        self.active = None    # (EMBEDDED, номер) | (FILE, номер в _files) | None
        self._default_done = False
        self._remembered = ""
        self.delay_ms = 0
        self._text = ""
        self._timer.stop()
        if hasattr(self, "_extractor"):
            self._extractor.cancel()
        self._set_ass(None)

    # ----- видео -----

    def load_video(self, path: str, remembered: str = ""):
        """Новое видео: найти файлы субтитров рядом; встроенные придут с tracksChanged.
        remembered — что было выбрано у этого видео в прошлый раз (см. state())"""
        if self.active and self.active[0] == EMBEDDED:
            self._qp.setActiveSubtitleTrack(-1)
        self._reset()
        self.video = path
        self._remembered = remembered
        if not is_url(path) and str(path).lower().endswith((".mkv", ".mka", ".mk3d", ".webm")):
            self._mkv = mkv_subs.subtitle_tracks(path)  # только заголовок файла — быстро
        if self._settings.get("subtitle_autoload") and not is_url(path):
            for sub_path in find_sidecar_subtitles(path):
                try:
                    self._files.append(SubtitleFile(sub_path))
                except (OSError, ValueError):
                    pass  # битый или пустой файл — просто пропускаем
        self._set_text("")
        self.tracks_changed.emit()

    def unload(self):
        self._qp.setActiveSubtitleTrack(-1)
        self._reset()
        self._set_text("")
        self.tracks_changed.emit()

    def _refresh_embedded(self):
        # Пока новый файл не загружен, дорожки у Qt ещё от прежнего; встроенных
        # может не быть вовсе — тогда выбор по умолчанию делается по media_ready
        if not self.video or not self._player.is_ready():
            return
        tracks = [(index, *track_info(meta, index)) for index, meta in enumerate(self._qp.subtitleTracks())]
        if tracks != self._embedded:
            self._embedded = tracks
            self.tracks_changed.emit()
        if not self._default_done:
            self._default_done = True
            self._choose_default()

    def state(self) -> str:
        """Выбор для памяти видео: off | embedded:N | file:путь; "" — нечего помнить"""
        if not self.video:
            return ""
        if not self.active:
            return "off"
        if self.active[0] == EMBEDDED:
            return f"embedded:{self.active[1]}"
        return f"file:{self._files[self.active[1]].path}"

    def _restore(self, state: str) -> bool:
        """Вернуть выбор, сделанный у этого видео раньше; False — не получилось"""
        kind, _, value = state.partition(":")
        if kind == "off":
            self.select(None, remember=False)
            return True
        if kind == "embedded" and value.isdigit():
            if any(index == int(value) for index, _label, _code in self._embedded):
                self.select((EMBEDDED, int(value)), remember=False)
                return True
        if kind == "file" and value:
            for i, sub in enumerate(self._files):
                if str(sub.path).lower() == value.lower():
                    self.select((FILE, i), remember=False)
                    return True
            try:  # файл, добавленный вручную в прошлый раз
                self._files.append(SubtitleFile(value))
            except (OSError, ValueError):
                return False
            self.select((FILE, len(self._files) - 1), remember=False)
            return True
        return False

    def _choose_default(self):
        """Своё видео — как в прошлый раз. Иначе: субтитры выключали — не включаем;
        выбирали язык — ищем его; иначе, как VLC, включаем файл рядом с видео."""
        if self._remembered and self._restore(self._remembered):
            return
        if not self._settings.get("subtitles_enabled"):
            return
        wanted = self._settings.get("subtitle_language")
        if wanted:
            for i, sub in enumerate(self._files):
                if language_of(sub.path) == wanted:
                    return self.select((FILE, i), remember=False)
            # Дорожку «только надписи» (signs) — лишь если другой на этом языке нет
            for index, _label, code in sorted(self._embedded, key=lambda t: _signs_only(t[1])):
                if code == wanted:
                    return self.select((EMBEDDED, index), remember=False)
        if self._files:
            self.select((FILE, 0), remember=False)

    # ----- список и выбор -----

    def tracks(self) -> list:
        """[(ключ, подпись)]: сначала «Выкл», потом встроенные, потом файлы"""
        items = [(None, tr("Выкл"))]
        items += [((EMBEDDED, index), label) for index, label, _code in self._embedded]
        items += [((FILE, i), sub.path.name) for i, sub in enumerate(self._files)]
        return items

    def label(self, key) -> str:
        return next((label for k, label in self.tracks() if k == key), tr("Выкл"))

    def select(self, key, remember: bool = True):
        self.active = key
        self._qp.setActiveSubtitleTrack(key[1] if key and key[0] == EMBEDDED else -1)
        path = self._files[key[1]].path if key and key[0] == FILE else None
        use_libass = path is not None and libass.is_ass(path) and libass.available() and not self._ass_failed(path)
        self._set_ass(path if use_libass else None)
        self._extractor.cancel()
        mkv = self._mkv_ass_track(key)
        if mkv is not None:
            # Пока libass-версия готовится — простой текст от Qt; из кэша она будет почти сразу
            self._extractor.start((self.video, key), self.video, mkv.number)
        if key and key[0] == FILE and not use_libass:
            self._timer.start()
        else:
            self._timer.stop()
        self._set_text("")
        self._update_file_text()
        if remember:
            self._settings.set("subtitles_enabled", key is not None)
            code = self._language(key)
            if code:
                self._settings.set("subtitle_language", code)
        self.tracks_changed.emit()

    def _language(self, key) -> str:
        if not key:
            return ""
        if key[0] == FILE:
            return language_of(self._files[key[1]].path)
        return next((code for index, _label, code in self._embedded if index == key[1]), "")

    def cycle(self):
        """Следующая дорожка по кругу (клавиша C), «Выкл» — тоже в круге"""
        keys = [key for key, _label in self.tracks()]
        if len(keys) <= 1:
            self.message.emit(tr("Субтитров нет"))
            return
        current = keys.index(self.active) if self.active in keys else 0
        key = keys[(current + 1) % len(keys)]
        self.select(key)
        self.message.emit(tr("Субтитры: {}").format(self.label(key)))

    def add_file(self, path: str) -> bool:
        """Подключить файл субтитров к текущему видео и сразу включить его"""
        if not self.video:
            return False
        for i, sub in enumerate(self._files):
            if str(sub.path).lower() == str(path).lower():
                self.select((FILE, i))
                return True
        try:
            sub = SubtitleFile(path)
        except (OSError, ValueError):
            return False
        self._files.append(sub)
        self.select((FILE, len(self._files) - 1))
        self.message.emit(tr("Субтитры: {}").format(sub.path.name))
        return True

    # ----- сдвиг по времени -----

    def change_delay(self, step_ms: int):
        """Субтитры раньше (минус) или позже (плюс), как G/H в VLC"""
        if self.active and self.active[0] == EMBEDDED and self._ass_path is None:
            self.message.emit(tr("Сдвиг по времени — только для субтитров из файла"))
            return
        if not self.active:
            return
        self.delay_ms = 0 if step_ms == 0 else self.delay_ms + step_ms
        self._update_file_text()
        self.message.emit(tr("Задержка субтитров: {} мс").format(
            f"{self.delay_ms:+d}" if self.delay_ms else "0"))

    # ----- текст -----

    def on_embedded_text(self, text: str):
        """Текст встроенной дорожки от VideoFrame (Qt его сам не рисует — см. там)"""
        if self.active and self.active[0] == EMBEDDED and self._ass_path is None:
            self._set_text(to_styled_text(text))

    # Скачок позиции больше этого (или назад) — перемотка. Обычно позиция приходит
    # каждые ~50 мс (~100 мс на скорости 2x)
    SEEK_JUMP_MS = 600

    def _on_position(self, position: int):
        jumped = position < self._last_position or position - self._last_position > self.SEEK_JUMP_MS
        self._last_position = position
        if jumped and self.active and self.active[0] == EMBEDDED:
            # Qt после перемотки не убирает прежнюю реплику до начала следующей —
            # убираем сами; новая придёт со своей репликой
            self._set_text("")
        self._update_file_text()

    # ----- libass -----

    _ass_path = None
    _ass_broken = set()   # файлы, которые libass не смогла прочитать — их показываем текстом

    def _set_ass(self, path):
        if path != self._ass_path:
            self._ass_path = path
            self.ass_changed.emit(path)

    def _ass_failed(self, path) -> bool:
        return str(path) in self._ass_broken

    def libass_failed(self, path):
        """libass не прочитала файл — показать его по-старому, текстом"""
        self._ass_broken.add(str(path))
        if self.active:
            self.select(self.active, remember=False)

    def _mkv_ass_track(self, key):
        """Дорожка ASS из MKV для встроенной дорожки Qt key — если её нарисует libass"""
        if not (key and key[0] == EMBEDDED and libass.available()) or not 0 <= key[1] < len(self._mkv):
            return None
        track = self._mkv[key[1]]  # порядок дорожек у Qt (ffmpeg) — как в файле
        if not track.is_ass or self._ass_failed(mkv_subs.cache_path(self.video, track.number)):
            return None
        return track

    def _on_mkv_ass_ready(self, key, path: str):
        if not path or key != (self.video, self.active):
            return  # не вышло (останется простой текст) или уже выбрали другое
        self._qp.setActiveSubtitleTrack(-1)  # дальше рисует libass, текст Qt не нужен
        self._set_text("")
        self._set_ass(path)
        self.tracks_changed.emit()

    @property
    def styled(self) -> bool:
        """Субтитры рисует libass (со шрифтами и оформлением), а не простым текстом"""
        return self._ass_path is not None

    @property
    def ass_path(self):
        """Файл, который сейчас рисует libass (или None)"""
        return self._ass_path

    def _update_file_text(self):
        if not (self.active and self.active[0] == FILE) or self._ass_path is not None:
            return
        sub = self._files[self.active[1]]
        self._set_text(sub.text_at(self._qp.position() - self.delay_ms))

    @property
    def text(self) -> str:
        """Что показано сейчас"""
        return self._text

    def _set_text(self, text: str):
        if text != self._text:
            self._text = text
            self.text_changed.emit(text)
