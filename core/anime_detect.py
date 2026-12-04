"""
Anime4K в режиме «Авто»: аниме это или нет.

Главная примета — японская звуковая дорожка (у релизов аниме она почти всегда есть):
MainWindow сообщает о ней через japanese_track(), и решение принимается сразу.
Проверено на настоящем аниме (Tokyo Revengers): признаки кадра ниже срабатывают
лишь на 1 кадре из 28 — у современного аниме нарисованные фоны с текстурой, свет и
зерно, по общей статистике оно как снятое камерой. Поэтому кадры — только запасной
путь для видео без японской дорожки, и он редко говорит «аниме».

Признаки кадра (уменьшенного до 320×180 — шум сжатия и зерно усредняются):
- soft — доля мягких перепадов яркости между соседями (2…8 уровней): светотень, текстуры,
  шум камеры. У аниме внутри заливок перепадов нет (zero), а на контурах они резкие;
- edge — доля резких перепадов (≥ 24): у аниме есть тёмные контуры;
- cover — какую долю кадра покрывают 64 самых частых цвета (по 32 уровня на канал):
  у аниме палитра бедная.
Кадр «как аниме»: мягких перепадов мало относительно ровных, контуры есть, палитра бедная.
Пороги проверены на фото (экран блокировки Windows, обои) и синтетике — живые фото не
проходят; на настоящих аниме и фильмах их стоит уточнять (признаки пишутся в журнал).
Тёмные, пересвеченные и однотонные кадры (затемнения, титры) не считаются. Решение —
голосованием по нескольким кадрам; имя с приметами релиза аниме ([SubsPlease] и т. п.)
снижает порог. Ошибки поправит выбор в меню видео (MainWindow).
Считается в отдельном потоке: на чистом Python это десятки миллисекунд на кадр.
"""

import re
import threading
from collections import Counter
from pathlib import Path

from PyQt6.QtCore import QElapsedTimer, QObject, Qt, pyqtSignal
from PyQt6.QtGui import QImage

from core import logs
from core.media_formats import is_url

SIZE = (320, 180)
SOFT_RATIO_MAX = 0.12   # soft / (soft + zero) не больше…
EDGE_MIN = 0.01         # …резких перепадов не меньше…
COVER_MIN = 0.70        # …и 64 частых цвета покрывают не меньше этой доли кадра

# Приметы релизов аниме в имени файла или папки
_NAME_HINTS = re.compile(
    r"^\[(?:SubsPlease|Erai-raws|HorribleSubs|Judas|ASW|EMBER|Anime Time|AnimeRG|Commie|"
    r"GJM|Kametsu|Beatrice-Raws|Ohys-Raws|Leopard-Raws|Moozzi2|Golumpa|Tsundere-Raws|"
    r"Anilibria|AniLibria\.TV|AniDub|SHIZA Project|AnimeVost|Dream Cast)\]"
    r"|\b(?:anime|аниме|аніме)\b",
    re.IGNORECASE,
)


def name_hint(path: str) -> bool:
    """Имя файла или папки похоже на релиз аниме"""
    if not path:
        return False
    if is_url(path):
        return bool(_NAME_HINTS.search(path))
    p = Path(path)
    return any(_NAME_HINTS.search(part) for part in (p.name, p.parent.name, p.parent.parent.name))


def frame_features(image: QImage):
    """{"zero", "soft", "edge", "cover"} для кадра или None, если кадр не годится для оценки"""
    img = image.scaled(*SIZE, Qt.AspectRatioMode.IgnoreAspectRatio,
                       Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_RGB888)
    if img.isNull():
        return None
    w, h, stride = img.width(), img.height(), img.bytesPerLine()
    ptr = img.constBits()
    ptr.setsize(img.sizeInBytes())
    data = bytes(ptr)
    luma, colors = [], Counter()
    for y in range(h):
        row = data[y * stride: y * stride + w * 3]
        for i in range(0, w * 3, 3):
            r, g, b = row[i], row[i + 1], row[i + 2]
            luma.append((r * 77 + g * 150 + b * 29) >> 8)
            colors[(r >> 3) << 10 | (g >> 3) << 5 | (b >> 3)] += 1
    n = w * h
    mean = sum(luma) / n
    spread = (sum((v - mean) ** 2 for v in luma) / n) ** 0.5
    if mean < 16 or mean > 240 or spread < 10:
        return None  # затемнение, вспышка, однотонный кадр — ничего не скажет
    zero = soft = edge = 0
    for y in range(h - 1):
        base = y * w
        for x in range(w - 1):
            v = luma[base + x]
            for d in (abs(v - luma[base + x + 1]), abs(v - luma[base + x + w])):
                if d <= 1:
                    zero += 1
                elif d <= 8:
                    soft += 1
                elif d >= 24:
                    edge += 1
    pairs = 2 * (w - 1) * (h - 1)
    cover = sum(count for _, count in colors.most_common(64)) / n
    return {"zero": zero / pairs, "soft": soft / pairs, "edge": edge / pairs, "cover": cover}


def looks_like_anime(f) -> bool:
    ratio = f["soft"] / max(1e-6, f["soft"] + f["zero"])
    return ratio <= SOFT_RATIO_MAX and f["edge"] >= EDGE_MIN and f["cover"] >= COVER_MIN


class AnimeDetector(QObject):
    """Смотрит первые кадры видео и один раз говорит decided(аниме или нет)"""

    decided = pyqtSignal(bool)
    _measured = pyqtSignal(object, int)   # из потока оценки — в главный поток

    INTERVAL_MS = 500
    SAMPLES = 8            # сколько годных кадров оценить
    NEED = 5               # сколько из них должны быть «как аниме»
    NEED_WITH_NAME = 3     # …если имя файла похоже на релиз аниме

    def __init__(self, parent=None):
        super().__init__(parent)
        self._sink = None
        self._clock = QElapsedTimer()
        self._votes = []
        self._hint = False
        self._busy = False
        self._generation = 0  # новое видео — результаты старых потоков не считаются
        self.result = None    # None — ещё не решено
        self._measured.connect(self._on_measured)

    def start(self, sink, path: str):
        """Начать оценку нового видео (кадры — из sink)"""
        self.stop()
        self._generation += 1
        self._busy = False
        self._votes, self.result = [], None
        self._hint = name_hint(path)
        self._clock.invalidate()
        self._sink = sink
        # Сигнал приходит из потока отрисовки — метод QObject, Qt передаст его в главный поток
        sink.videoFrameChanged.connect(self._on_frame)

    def set_sink(self, sink):
        """Видео стало выводиться в другое окно (мини-плеер)"""
        if self._sink is not None:
            self._sink.videoFrameChanged.disconnect(self._on_frame)
            self._sink = sink
            sink.videoFrameChanged.connect(self._on_frame)

    def stop(self):
        if self._sink is not None:
            self._sink.videoFrameChanged.disconnect(self._on_frame)
            self._sink = None

    def _on_frame(self, frame):
        if self._sink is None or self._busy or not frame.isValid():
            return
        if self._clock.isValid() and self._clock.elapsed() < self.INTERVAL_MS:
            return
        self._clock.start()
        image = frame.toImage()  # кадр не храним — сразу в картинку
        if image.isNull():
            return
        self._busy = True
        threading.Thread(target=self._measure, args=(image, self._generation), daemon=True).start()

    def japanese_track(self):
        """У видео есть японская звуковая дорожка — это аниме, кадры можно не смотреть"""
        if self._sink is None or self.result is not None:
            return
        self.result = True
        logs.log.info("Anime4K авто: аниме — есть японская звуковая дорожка")
        self.stop()
        self.decided.emit(True)

    def _measure(self, image, generation):
        try:
            features = frame_features(image)
        except Exception:  # оценка — не повод ронять программу
            logs.log.exception("Anime4K авто: не удалось оценить кадр")
            features = None
        self._measured.emit(features, generation)

    def _on_measured(self, features, generation):
        if generation != self._generation:
            return
        self._busy = False
        if self._sink is None or features is None:
            return
        self._votes.append(looks_like_anime(features))
        logs.log.info("Anime4K авто: кадр zero=%.2f soft=%.2f edge=%.3f cover=%.2f → %s",
                      features["zero"], features["soft"], features["edge"], features["cover"], self._votes[-1])
        if len(self._votes) >= self.SAMPLES:
            need = self.NEED_WITH_NAME if self._hint else self.NEED
            self.result = sum(self._votes) >= need
            logs.log.info("Anime4K авто: %s — %d из %d кадров, имя %s", "аниме" if self.result else "не аниме",
                          sum(self._votes), len(self._votes), "похоже" if self._hint else "не подсказывает")
            self.stop()
            self.decided.emit(self.result)
