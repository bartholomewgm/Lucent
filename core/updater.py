"""
Обновление прямо из приложения: скачать установщик новой версии и поставить его.

Скачивание — UpdateDownloader (QNetworkAccessManager, прогресс, проверка SHA-256 из
описания релиза на GitHub). Установка — install(): файлы работающей программы Windows
заменить не даёт, поэтому Lucent запускает скрытый PowerShell и выходит, а тот
дожидается выхода, ставит установщик тихо (/VERYSILENT) и открывает Lucent снова.
Видео, которое смотрели, откроется с того же места (setting resume_after_update).
"""

import base64
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QObject, QUrl, pyqtSignal
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from core.version import APP_VERSION

# Тот же AppId, что в installer/lucent.iss: по нему находим, куда установлен Lucent
UNINSTALL_KEY = r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{7C1F4E52-3A9B-4D6E-9A41-5E2B8C0D7F13}_is1"
SETUP_ARGS = ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/NOCANCEL")
DOWNLOAD_DIR = Path(tempfile.gettempdir()) / "Lucent-update"


def can_install() -> bool:
    """Ставить можно только из собранной программы; из исходников — страница релиза"""
    return getattr(sys, "frozen", False) and sys.platform == "win32"


class UpdateDownloader(QObject):
    progress = pyqtSignal(int, int)  # получено байт, всего (0 — неизвестно)
    finished = pyqtSignal(str)       # путь к скачанному установщику
    failed = pyqtSignal(str)         # текст ошибки

    def __init__(self, parent=None):
        super().__init__(parent)
        self._network = QNetworkAccessManager(self)
        self._reply = None
        self._file = None
        self._hash = None
        self._sha256 = ""
        self.path = None

    def start(self, url: str, sha256: str = "", name: str = "Lucent-Setup.exe"):
        self.cancel()
        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        self.path = DOWNLOAD_DIR / name
        self._sha256 = sha256.lower()
        self._hash = hashlib.sha256()
        try:
            self._file = open(self.path, "wb")
        except OSError as e:
            self.failed.emit(str(e))
            return
        request = QNetworkRequest(QUrl(url))
        request.setRawHeader(b"User-Agent", f"Lucent/{APP_VERSION}".encode())
        request.setRawHeader(b"Accept", b"application/octet-stream")
        # GitHub отдаёт файл через перенаправление на свой CDN
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
        request.setTransferTimeout(30000)  # тишина 30 с — обрыв
        self._reply = self._network.get(request)
        self._reply.readyRead.connect(self._on_ready_read)
        self._reply.downloadProgress.connect(lambda got, total: self.progress.emit(got, max(total, 0)))
        self._reply.finished.connect(self._on_finished)

    def is_running(self) -> bool:
        return self._reply is not None

    def cancel(self):
        reply, self._reply = self._reply, None
        if reply is not None:
            reply.finished.disconnect()
            reply.abort()
            reply.deleteLater()
        self._close_file(remove=True)

    def _on_ready_read(self):
        data = bytes(self._reply.readAll())
        self._hash.update(data)
        try:
            self._file.write(data)
        except OSError as e:
            self.cancel()
            self.failed.emit(str(e))

    def _close_file(self, remove: bool):
        if self._file is not None:
            self._file.close()
            self._file = None
            if remove and self.path is not None:
                try:
                    self.path.unlink()
                except OSError:
                    pass

    def _on_finished(self):
        reply, self._reply = self._reply, None
        reply.deleteLater()
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self._close_file(remove=True)
            self.failed.emit(reply.errorString())
            return
        self._on_ready_read_rest(reply)
        self._close_file(remove=False)
        digest = self._hash.hexdigest()
        with open(self.path, "rb") as f:
            is_exe = f.read(2) == b"MZ"
        if not is_exe or (self._sha256 and digest != self._sha256):
            # Файл повреждён или подменён — такой не запускаем
            self._close_file(remove=False)
            try:
                self.path.unlink()
            except OSError:
                pass
            self.failed.emit("checksum")
            return
        self.finished.emit(str(self.path))

    def _on_ready_read_rest(self, reply):
        rest = bytes(reply.readAll())
        if rest:
            self._hash.update(rest)
            self._file.write(rest)


def _ps_quote(text: str) -> str:
    return "'" + str(text).replace("'", "''") + "'"


def install_script(setup: str, pid: int, app_exe: str) -> str:
    """PowerShell: дождаться выхода Lucent, тихо поставить, открыть установленный Lucent"""
    args = ",".join(_ps_quote(a) for a in SETUP_ARGS)
    return "\n".join([
        "$ErrorActionPreference = 'SilentlyContinue'",
        f"$p = Get-Process -Id {int(pid)}",
        "if ($p) { [void]$p.WaitForExit(60000) }",
        f"Start-Process -FilePath {_ps_quote(setup)} -ArgumentList {args} -Wait",
        f"$exe = {_ps_quote(app_exe)}",
        f"$dir = (Get-ItemProperty -LiteralPath {_ps_quote(UNINSTALL_KEY)}).InstallLocation",
        "if ($dir -and (Test-Path -LiteralPath (Join-Path $dir 'Lucent.exe'))) { $exe = Join-Path $dir 'Lucent.exe' }",
        "Start-Process -FilePath $exe",
        f"Remove-Item -LiteralPath {_ps_quote(setup)} -Force",
    ])


def install(setup: str, app_exe: str = None, launcher=subprocess.Popen) -> bool:
    """Запустить установку после выхода из Lucent (сам выход — за вызывающим)"""
    script = install_script(setup, os.getpid(), app_exe or sys.executable)
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden",
               "-EncodedCommand", encoded]
    flags = 0
    if sys.platform == "win32":
        flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    try:
        launcher(command, creationflags=flags, close_fds=True,
                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return False
    return True
