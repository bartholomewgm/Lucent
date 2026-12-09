"""
Горячие клавиши: список действий, клавиши по умолчанию и свои, заданные в настройках.

У действия до двух клавиш (основная и запасная, как Пробел и K). В настройках
(«hotkeys») хранятся только изменённые действия: строки «id=Клавиша1|Клавиша2»,
пусто после «=» — клавиш нет. Клавиши — в переносимом виде QKeySequence
(«Ctrl+Right», «Shift+S»), на экране — как принято в системе.

Подсказки вроде «Полный экран (F)» — переводимые строки с клавишей по умолчанию;
key_filter() подменяет её на текущую (подключён к tr() в core/i18n.py).
"""

import re

from PyQt6.QtCore import QKeyCombination, Qt
from PyQt6.QtGui import QKeySequence

# (id, название — ключ перевода, клавиши по умолчанию)
ACTIONS = [
    ("play_pause", "Пауза / воспроизведение", ["Space", "K"]),
    ("fullscreen", "Полный экран", ["F", "F11"]),
    ("forward", "Вперёд на 5 секунд", ["Right", "L"]),
    ("backward", "Назад на 5 секунд", ["Left", "J"]),
    ("forward_long", "Вперёд на 30 секунд", ["Ctrl+Right"]),
    ("backward_long", "Назад на 30 секунд", ["Ctrl+Left"]),
    ("to_start", "В начало видео", ["Home"]),
    ("to_end", "В конец видео", ["End"]),
    ("volume_up", "Громче", ["Up"]),
    ("volume_down", "Тише", ["Down"]),
    ("mute", "Без звука", ["M"]),
    ("next", "Следующее видео", ["N"]),
    ("prev", "Предыдущее видео", ["P"]),
    ("speed_down", "Медленнее", ["["]),
    ("speed_up", "Быстрее", ["]"]),
    ("speed_reset", "Обычная скорость", ["Backspace"]),
    ("subtitles", "Субтитры: следующая дорожка", ["C", "V"]),
    ("sub_earlier", "Субтитры раньше", ["G"]),
    ("sub_later", "Субтитры позже", ["H"]),
    ("audio", "Звуковая дорожка: следующая", ["B"]),
    ("aspect", "Формат картинки", ["A"]),
    ("snapshot", "Снимок кадра", ["Shift+S"]),
    ("mini", "Мини-плеер", ["Ctrl+M"]),
    ("playlist", "Показать / скрыть плейлист", ["Ctrl+L"]),
    ("open", "Добавить видео", ["Ctrl+O"]),
    ("open_url", "Открыть ссылку", ["Ctrl+U"]),
    ("properties", "Свойства видео", ["Ctrl+I"]),
    ("settings", "Настройки", ["Ctrl+,"]),
    ("reload", "Открыть видео заново", ["F5"]),
    ("remove", "Убрать видео из очереди", ["Delete"]),
    ("quit", "Закрыть Lucent", ["Ctrl+Q"]),
]
DEFAULTS = {action_id: keys for action_id, _title, keys in ACTIONS}
TITLES = {action_id: title for action_id, title, _keys in ACTIONS}
MAX_KEYS = 2
RESERVED = ("Esc",)  # выход из полного экрана и мини-плеера — не переназначается

_current = {}  # id → клавиши (только изменённые), см. load()


def normalize(key: str) -> str:
    """Клавиша в переносимом виде; «» — не клавиша"""
    if not key:
        return ""
    sequence = QKeySequence(key)
    if sequence.count() != 1:  # только одно сочетание, не цепочка «Ctrl+K, Ctrl+C»
        return ""
    return sequence.toString(QKeySequence.SequenceFormat.PortableText)


# Клавиши-символы по их месту на клавиатуре (виртуальный код Windows → латинская клавиша):
# в русской раскладке K приходит как «Л», [ — как «Х», а Shift+1 — как «!»
_OEM_KEYS = {0xBA: ";", 0xBB: "=", 0xBC: ",", 0xBD: "-", 0xBE: ".", 0xBF: "/", 0xC0: "`",
             0xDB: "[", 0xDC: "\\", 0xDD: "]", 0xDE: "'"}
_MODIFIERS = (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier
              | Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier)


def from_event(event) -> str:
    """Нажатая клавиша в переносимом виде, независимо от раскладки и Shift: «K», «Shift+1», «Ctrl+[»"""
    key = event.key()
    vk = event.nativeVirtualKey()
    if 0x41 <= vk <= 0x5A or 0x30 <= vk <= 0x39:  # A–Z, 0–9
        key = vk
    elif vk in _OEM_KEYS:
        key = QKeySequence(_OEM_KEYS[vk])[0].key()
    combination = QKeyCombination(event.modifiers() & _MODIFIERS, Qt.Key(key))
    return normalize(QKeySequence(combination).toString(QKeySequence.SequenceFormat.PortableText))


def action_for(key: str):
    """Действие, которому назначена клавиша (или None)"""
    return owner(key) if key else None


def display(key: str) -> str:
    """Клавиша для показа на экране (с учётом системы)"""
    return QKeySequence(key).toString(QKeySequence.SequenceFormat.NativeText) or key


def parse(items) -> dict:
    """Строки из настроек → {id: [клавиши]}"""
    result = {}
    for item in items or []:
        action_id, sep, keys = str(item).partition("=")
        if sep and action_id in DEFAULTS:
            result[action_id] = [k for k in (normalize(k) for k in keys.split("|")) if k][:MAX_KEYS]
    return result


def serialize(custom: dict) -> list:
    return [f"{action_id}={'|'.join(keys)}" for action_id, keys in custom.items()
            if keys != DEFAULTS.get(action_id)]


def load(settings):
    """Прочитать свои клавиши из настроек (вызывать при запуске и при изменении «hotkeys»)"""
    _current.clear()
    _current.update(parse(settings.get("hotkeys")))


def keys(action_id: str, custom: dict = None) -> list:
    custom = _current if custom is None else custom
    return list(custom.get(action_id, DEFAULTS[action_id]))


def all_keys(custom: dict = None) -> dict:
    return {action_id: keys(action_id, custom) for action_id in DEFAULTS}


def owner(key: str, custom: dict = None, skip: str = None):
    """У какого действия уже есть эта клавиша (кроме skip)"""
    key = normalize(key)
    for action_id, action_keys in all_keys(custom).items():
        if action_id != skip and key in action_keys:
            return action_id
    return None


def assign(custom: dict, action_id: str, slot: int, key: str) -> str:
    """Поставить клавишу действию (slot — 0 или 1); у другого действия она снимается.
    Возвращает id действия, у которого её забрали (или None)"""
    key = normalize(key)
    taken = owner(key, custom, skip=action_id) if key else None
    if taken:
        custom[taken] = [k for k in keys(taken, custom) if k != key]
    current = keys(action_id, custom)
    current = [k for k in current if k != key]
    if slot < len(current):
        current[slot] = key
    elif key:
        current.append(key)
    custom[action_id] = [k for k in current if k][:MAX_KEYS]
    return taken


# ----- подсказки с клавишами -----

_HINT = re.compile(r"\(([^()]+)\)\s*$")
_ARROWS = {"Up": "↑", "Down": "↓", "Left": "←", "Right": "→"}


def _short(key: str) -> str:
    return _ARROWS.get(key, display(key))


def key_filter(text: str) -> str:
    """«Полный экран (F)» → «Полный экран (F11)», если клавишу сменили; «(↑/↓)» — громкость"""
    if not _current:
        return text
    match = _HINT.search(text)
    if not match:
        return text
    hint = match.group(1)
    if hint == "↑/↓":
        up, down = keys("volume_up"), keys("volume_down")
        new = "/".join(_short(k[0]) for k in (up, down) if k)
    else:
        action_id = next((a for a, _t, default in ACTIONS if default and default[0] == hint), None)
        if action_id is None or action_id not in _current:
            return text
        current = keys(action_id)
        new = _short(current[0]) if current else ""
    if not new:
        return text[:match.start()].rstrip()
    return f"{text[:match.start()]}({new})"
