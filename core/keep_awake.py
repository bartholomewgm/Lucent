"""
Не давать Windows гасить монитор и засыпать, пока идёт видео.

Во время просмотра мышь и клавиатура стоят — система считает, что пользователь отошёл,
и через заданное время выключает экран. SetThreadExecutionState с ES_DISPLAY_REQUIRED
говорит «экран нужен», пока флаг не снят. Состояние — на поток, поэтому вызывать
только из потока интерфейса.
"""

import sys

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

_active = False


def set_active(active: bool) -> bool:
    """True — держать экран включённым, False — вернуть обычное поведение системы"""
    global _active
    if active == _active or sys.platform != "win32":
        return _active
    import ctypes
    flags = ES_CONTINUOUS | (ES_DISPLAY_REQUIRED | ES_SYSTEM_REQUIRED if active else 0)
    if ctypes.windll.kernel32.SetThreadExecutionState(flags):
        _active = active
    return _active


def is_active() -> bool:
    return _active
