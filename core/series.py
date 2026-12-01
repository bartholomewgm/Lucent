"""
Сериалы: номер серии из имени файла и поиск следующей серии.

Понимает распространённые имена: «Show.S01E02.1080p», «show 1x02», «Сериал — Серия 3»,
«Show Episode 5», аниме «[Group] Show - 03 [1080p]». Следующая серия — того же
сериала (имя без номера совпадает), номер на один больше; после последней серии
сезона — первая серия следующего сезона.
"""

import re
from pathlib import Path

from core.media_formats import VIDEO_EXTENSIONS, is_url

# (шаблон, есть ли в нём сезон) — по порядку надёжности
_PATTERNS = (
    (re.compile(r"[Ss](\d{1,2})[ ._-]*[Ee](\d{1,3})"), True),                       # S01E02
    (re.compile(r"(?<!\d)(\d{1,2})[xх](\d{1,3})(?!\d)"), True),                      # 1x02
    (re.compile(r"(?:сезон|season)[ ._-]*(\d{1,2}).*?(?:серия|episode|эпизод)[ ._-]*(\d{1,3})", re.I), True),
    (re.compile(r"(?:серия|эпизод|episode|ep|e)[ ._-]*(\d{1,3})(?!\d)", re.I), False),  # Серия 3, Episode 5, E05
    (re.compile(r"(?<![\dA-Za-z])-[ ._]*(\d{1,3})(?:v\d)?(?![\dA-Za-z])"), False),   # аниме: «Show - 03»
)
# Это не номер серии: качество, год, кодек
_NOISE = re.compile(r"\b(?:\d{3,4}p|[12]\d{3}|x26[45]|h\.?26[45]|10bit|8bit|\d+k)\b", re.I)


def parse_episode(name: str):
    """(сезон, серия) из имени файла; сезона нет — 1; не серия — None"""
    stem = _NOISE.sub(" ", Path(name).stem)
    for pattern, with_season in _PATTERNS:
        match = pattern.search(stem)
        if match:
            if with_season:
                return int(match.group(1)), int(match.group(2))
            return 1, int(match.group(1))
    return None


def series_key(name: str) -> str:
    """Название сериала: имя без номера серии, качества и мусора — чтобы сравнивать файлы"""
    stem = Path(name).stem
    stem = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", stem)  # [Группа], (2019)
    stem = _NOISE.sub(" ", stem)
    for pattern, _ in _PATTERNS:
        match = pattern.search(stem)
        if match:
            stem = stem[:match.start()]  # всё после номера — название серии, качество и т. п.
            break
    stem = re.sub(r"(?:сезон|season)[ ._-]*\d+", " ", stem, flags=re.I)
    return re.sub(r"[\W_]+", " ", stem).strip().lower()


def _candidates(path: Path, queue) -> list:
    files = [Path(p) for p in queue if not is_url(p)]
    try:
        files += [f for f in path.parent.iterdir() if f.suffix.lower() in VIDEO_EXTENSIONS and f.is_file()]
    except OSError:
        pass
    seen, unique = set(), []
    for f in files:
        key = str(f).lower()
        if key not in seen:
            seen.add(key)
            unique.append(f)
    return unique


def find_next_episode(current: str, queue=()):
    """Следующая серия после current: из очереди или той же папки; None — нет или это не сериал"""
    if is_url(current):
        return None
    path = Path(current)
    episode = parse_episode(path.name)
    if episode is None:
        return None
    key = series_key(path.name)
    best = None
    for candidate in _candidates(path, queue):
        if str(candidate).lower() == str(path).lower():
            continue
        other = parse_episode(candidate.name)
        if other is None or other <= episode or series_key(candidate.name) != key:
            continue
        # Ближайшая серия после текущей: следующая по номеру, либо начало следующего сезона
        if best is None or other < best[0]:
            best = (other, candidate)
    if best is None:
        return None
    (season, number), candidate = best
    same_season_next = season == episode[0] and number == episode[1] + 1
    next_season_start = season == episode[0] + 1 and number <= 1
    return str(candidate) if same_season_next or next_season_start else None
