"""
Системные медиакнопки Windows (System Media Transport Controls): клавиши
«Пауза/Воспроизведение», «Следующий», «Предыдущий» на клавиатуре и в наушниках
работают, даже когда окно Lucent не в фокусе, а во всплывающей панели громкости
Windows видно название видео — как у Chrome, Spotify и «Медиаплеера».

WinRT вызывается через ctypes напрямую (как это делают на C++), без лишних пакетов:
ISystemMediaTransportControlsInterop::GetForWindow(hwnd) → ISystemMediaTransportControls.
Номера методов в таблицах (vtable) — по порядку объявлений в windows.media.h.
Нет Windows 10+ или что-то не так — молча работаем без системных кнопок.
"""

import ctypes
import sys
from ctypes import HRESULT, POINTER, byref, c_int, c_uint, c_void_p, wintypes

from PyQt6.QtCore import QObject, pyqtSignal

PLAY, PAUSE, STOP, NEXT, PREVIOUS = 0, 1, 2, 6, 7  # SystemMediaTransportControlsButton
STATUS_CLOSED, STATUS_STOPPED, STATUS_PLAYING, STATUS_PAUSED = 0, 2, 3, 4  # MediaPlaybackStatus
TYPE_VIDEO = 2  # MediaPlaybackType


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]

    @classmethod
    def parse(cls, text: str) -> "GUID":
        import uuid
        u = uuid.UUID(text)
        g = cls(u.time_low, u.time_mid, u.time_hi_version)
        g.Data4[:] = list(u.bytes[8:])
        return g


IID_INTEROP = GUID.parse("ddb0472d-c911-4a1f-86d9-dc3d71a95f5a")   # ISystemMediaTransportControlsInterop
IID_SMTC = GUID.parse("99fa3ff4-1742-42a6-902e-087d41f965ec")      # ISystemMediaTransportControls
IID_UNKNOWN = GUID.parse("00000000-0000-0000-c000-000000000046")
IID_AGILE = GUID.parse("94ea2b94-e9cc-49e0-c0ff-ee64ca8f5b90")     # IAgileObject: звать можно из любого потока
# TypedEventHandler<SystemMediaTransportControls, SystemMediaTransportControlsButtonPressedEventArgs>
IID_BUTTON_HANDLER = GUID.parse("0557e996-7b23-5bae-aa81-ea0d671143a4")

# Номера методов: 0–2 IUnknown, 3–5 IInspectable, дальше — свои
SMTC_PUT_PLAYBACK_STATUS = 7
SMTC_GET_DISPLAY_UPDATER = 8
SMTC_PUT_IS_ENABLED = 11
SMTC_PUT_IS_PLAY_ENABLED = 13
SMTC_PUT_IS_PAUSE_ENABLED = 17
SMTC_PUT_IS_PREVIOUS_ENABLED = 25
SMTC_PUT_IS_NEXT_ENABLED = 27
SMTC_ADD_BUTTON_PRESSED = 32
UPDATER_PUT_TYPE = 7
UPDATER_GET_VIDEO_PROPERTIES = 13
UPDATER_CLEAR_ALL = 16
UPDATER_UPDATE = 17
VIDEO_PUT_TITLE = 7
VIDEO_PUT_SUBTITLE = 9
ARGS_GET_BUTTON = 6


def _call(obj, index, *args, argtypes=()):
    """Вызвать метод COM-объекта по номеру в таблице; ошибка — OSError"""
    vtable = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
    prototype = ctypes.WINFUNCTYPE(HRESULT, c_void_p, *argtypes)
    return prototype(vtable[index])(obj, *args)


_combase = None


def _winrt():
    """combase.dll с описанием аргументов — один раз на программу"""
    global _combase
    if _combase is None:
        lib = ctypes.WinDLL("combase")
        lib.WindowsCreateString.argtypes = (wintypes.LPCWSTR, c_uint, POINTER(c_void_p))
        lib.WindowsDeleteString.argtypes = (c_void_p,)
        lib.RoGetActivationFactory.argtypes = (c_void_p, POINTER(GUID), POINTER(c_void_p))
        _combase = lib
    return _combase


def _release(obj):
    if obj:
        _call(obj, 2)


class _ButtonHandler(ctypes.Structure):
    """COM-делегат на ctypes: Windows вызывает Invoke при нажатии медиакнопки"""

    _fields_ = [("vtable", POINTER(c_void_p)), ("refs", c_uint)]


class MediaControls(QObject):
    button_pressed = pyqtSignal(int)  # PLAY / PAUSE / STOP / NEXT / PREVIOUS (в главном потоке)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._smtc = None
        self._updater = None
        self._handler = None
        self._keep = []  # ctypes-объекты делегата живут, пока жива программа
        self.available = False

    def attach(self, hwnd: int) -> bool:
        """Подключиться к окну; False — системные кнопки недоступны"""
        if sys.platform != "win32" or self._smtc:
            return self.available
        try:
            self._attach(hwnd)
            self.available = True
        except (OSError, AttributeError, ValueError):
            self.available = False
        return self.available

    def _attach(self, hwnd: int):
        combase = _winrt()
        name = "Windows.Media.SystemMediaTransportControls"
        hstring = c_void_p()
        combase.WindowsCreateString(name, len(name), byref(hstring))
        interop = c_void_p()
        try:
            hr = combase.RoGetActivationFactory(hstring, byref(IID_INTEROP), byref(interop))
        finally:
            combase.WindowsDeleteString(hstring)
        if hr < 0:
            raise OSError(hr)
        smtc = c_void_p()
        try:
            # GetForWindow — первый свой метод интерфейса (после IInspectable)
            _call(interop, 6, wintypes.HWND(hwnd), byref(IID_SMTC), byref(smtc),
                  argtypes=(wintypes.HWND, POINTER(GUID), POINTER(c_void_p)))
        finally:
            _release(interop)
        self._smtc = smtc
        for index in (SMTC_PUT_IS_ENABLED, SMTC_PUT_IS_PLAY_ENABLED, SMTC_PUT_IS_PAUSE_ENABLED,
                      SMTC_PUT_IS_PREVIOUS_ENABLED, SMTC_PUT_IS_NEXT_ENABLED):
            _call(smtc, index, True, argtypes=(wintypes.BOOLEAN,))
        updater = c_void_p()
        _call(smtc, SMTC_GET_DISPLAY_UPDATER, byref(updater), argtypes=(POINTER(c_void_p),))
        self._updater = updater
        _call(updater, UPDATER_PUT_TYPE, TYPE_VIDEO, argtypes=(c_int,))
        self._subscribe()

    def _subscribe(self):
        """Подписка на нажатия: делегат с QueryInterface/AddRef/Release/Invoke на ctypes"""
        QI = ctypes.WINFUNCTYPE(HRESULT, c_void_p, POINTER(GUID), POINTER(c_void_p))
        REF = ctypes.WINFUNCTYPE(c_uint, c_void_p)
        INVOKE = ctypes.WINFUNCTYPE(HRESULT, c_void_p, c_void_p, c_void_p)

        def same(a, b):
            return bytes(a) == bytes(b)

        def query_interface(this, riid, out):
            iid = riid.contents
            if any(same(iid, known) for known in (IID_UNKNOWN, IID_AGILE, IID_BUTTON_HANDLER)):
                out[0] = this
                return 0
            out[0] = None
            return -2147467262  # E_NOINTERFACE

        def add_ref(this):
            return 2  # объект живёт до конца программы — счётчик не нужен

        def release(this):
            return 1

        def invoke(this, sender, args):
            # Поток Windows, не главный: только читаем кнопку и шлём сигнал (Qt доставит в главный)
            button = c_int(-1)
            try:
                _call(args, ARGS_GET_BUTTON, byref(button), argtypes=(POINTER(c_int),))
                self.button_pressed.emit(button.value)
            except OSError:
                pass
            return 0

        functions = (QI(query_interface), REF(add_ref), REF(release), INVOKE(invoke))
        vtable = (c_void_p * 4)(*[ctypes.cast(f, c_void_p) for f in functions])
        handler = _ButtonHandler(ctypes.cast(vtable, POINTER(c_void_p)), 1)
        self._keep += [functions, vtable, handler]
        token = ctypes.c_int64()
        _call(self._smtc, SMTC_ADD_BUTTON_PRESSED, byref(handler), byref(token),
              argtypes=(c_void_p, POINTER(ctypes.c_int64)))

    # ----- состояние для Windows -----

    def set_status(self, status: int):
        if self._smtc:
            try:
                _call(self._smtc, SMTC_PUT_PLAYBACK_STATUS, status, argtypes=(c_int,))
            except OSError:
                pass

    def set_title(self, title: str, subtitle: str = ""):
        """Название во всплывающей панели Windows; пустое — убрать сведения о видео"""
        if not self._updater:
            return
        combase = _winrt()
        try:
            if not title:
                _call(self._updater, UPDATER_CLEAR_ALL)
                _call(self._updater, UPDATER_PUT_TYPE, TYPE_VIDEO, argtypes=(c_int,))
                _call(self._updater, UPDATER_UPDATE)
                return
            video = c_void_p()
            _call(self._updater, UPDATER_GET_VIDEO_PROPERTIES, byref(video), argtypes=(POINTER(c_void_p),))
            for index, text in ((VIDEO_PUT_TITLE, title), (VIDEO_PUT_SUBTITLE, subtitle)):
                hstring = c_void_p()
                combase.WindowsCreateString(text, len(text), byref(hstring))
                try:
                    _call(video, index, hstring, argtypes=(c_void_p,))
                finally:
                    combase.WindowsDeleteString(hstring)
            _release(video)
            _call(self._updater, UPDATER_UPDATE)
        except OSError:
            pass
