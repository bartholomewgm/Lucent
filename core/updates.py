"""
Проверка обновлений: последний релиз на GitHub новее этой версии — сигнал
update_available. Не чаще раза в сутки, тихо: нет сети — ничего не показываем.

Сначала API GitHub (там и текст «что нового»). Но API пускает только 60 запросов в час
с одного IP — за общим адресом (мобильный оператор, общежитие, офис) лимит кончается,
и GitHub отвечает 403/429. Тогда версия — из перенаправления обычной страницы
github.com/…/releases/latest → …/releases/tag/v1.4.0: у неё такого лимита нет.
"""

import json
import re
import time

from PyQt6.QtCore import QObject, QUrl, pyqtSignal
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from core.version import APP_VERSION, GITHUB_REPO, RELEASES_URL

API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
LATEST_URL = RELEASES_URL  # перенаправляет на страницу последнего релиза
RATE_LIMITED = (403, 429)
CHECK_EVERY_S = 24 * 3600
TIMEOUT_MS = 10000
SETUP_NAME = "Lucent-Setup.exe"


def parse_version(text: str) -> tuple:
    """«v1.2.0», «1.2», «Lucent 1.2.3» → (1, 2, 3); не версия — ()"""
    match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text or "")
    return tuple(int(part or 0) for part in match.groups()) if match else ()


def setup_asset(release: dict) -> tuple:
    """Установщик из файлов релиза: (ссылка, sha256) или ("", "")"""
    assets = [a for a in release.get("assets") or [] if isinstance(a, dict)]
    for asset in sorted(assets, key=lambda a: a.get("name") != SETUP_NAME):
        name = str(asset.get("name") or "")
        url = str(asset.get("browser_download_url") or "")
        if url and name.lower().endswith(".exe") and "setup" in name.lower():
            digest = str(asset.get("digest") or "")
            sha = digest.split(":", 1)[1].lower() if digest.lower().startswith("sha256:") else ""
            return url, sha
    return "", ""


class UpdateChecker(QObject):
    update_available = pyqtSignal(str, str, str)  # версия, страница релиза, что нового
    finished = pyqtSignal(str)                    # для кнопки в настройках: итог проверки

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self._settings = settings
        self._network = QNetworkAccessManager(self)
        self._reply = None
        self._manual = False
        self.latest_version = ""  # последняя версия на GitHub (после проверки)
        self.setup_url = ""       # установщик этой версии (для обновления из приложения)
        self.setup_sha256 = ""    # его SHA-256 из описания релиза; без API — неизвестна

    def check_if_due(self):
        """При запуске: проверить, если включено и прошли сутки с прошлой проверки"""
        if not self._settings.get("check_updates"):
            return
        if time.time() - self._settings.get("last_update_check") < CHECK_EVERY_S:
            return
        self.check(manual=False)

    def check(self, manual: bool = True):
        """manual — по кнопке: показываем и «уже последняя», и пропущенную версию"""
        if self._reply is not None:
            return
        self._manual = manual
        request = QNetworkRequest(QUrl(API_URL))
        request.setRawHeader(b"Accept", b"application/vnd.github+json")
        request.setRawHeader(b"User-Agent", f"Lucent/{APP_VERSION}".encode())
        request.setTransferTimeout(TIMEOUT_MS)
        self._reply = self._network.get(request)
        self._reply.finished.connect(self._on_finished)

    def _check_by_redirect(self):
        """Запасной путь: куда перенаправляет страница последнего релиза"""
        request = QNetworkRequest(QUrl(LATEST_URL))
        request.setRawHeader(b"User-Agent", f"Lucent/{APP_VERSION}".encode())
        request.setAttribute(QNetworkRequest.Attribute.RedirectPolicyAttribute,
                             QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        request.setTransferTimeout(TIMEOUT_MS)
        self._reply = self._network.head(request)
        self._reply.finished.connect(self._on_redirect_finished)

    def _on_redirect_finished(self):
        reply, self._reply = self._reply, None
        reply.deleteLater()
        target = reply.attribute(QNetworkRequest.Attribute.RedirectionTargetAttribute)
        tag = target.toString() if isinstance(target, QUrl) else ""
        if not tag:
            tag = bytes(reply.rawHeader(b"Location")).decode("utf-8", "replace")
        if "/tag/" not in tag:
            self.finished.emit("error")
            return
        page = reply.url().resolved(QUrl(tag)).toString()
        # Файлы релиза лежат по постоянному адресу …/releases/download/<тег>/<имя>
        self.setup_url = page.replace("/releases/tag/", "/releases/download/", 1) + "/" + SETUP_NAME
        self.setup_sha256 = ""
        self._report(parse_version(tag.rsplit("/tag/", 1)[1]), page, "")

    def _on_finished(self):
        reply, self._reply = self._reply, None
        reply.deleteLater()
        status = reply.attribute(QNetworkRequest.Attribute.HttpStatusCodeAttribute)
        if status in RATE_LIMITED:
            self._check_by_redirect()  # лимит API кончился — версия по перенаправлению
            return
        if reply.error() != QNetworkReply.NetworkError.NoError:
            self.finished.emit("error")
            return
        try:
            data = json.loads(bytes(reply.readAll()).decode("utf-8"))
        except ValueError:
            self.finished.emit("error")
            return
        self.setup_url, self.setup_sha256 = setup_asset(data)
        self._report(parse_version(data.get("tag_name") or data.get("name") or ""),
                     data.get("html_url") or "", (data.get("body") or "").strip())

    def _report(self, latest: tuple, page: str, notes: str):
        if not latest:
            self.finished.emit("error")
            return
        self._settings.set("last_update_check", int(time.time()))
        if latest <= parse_version(APP_VERSION):
            self.finished.emit("latest")
            return
        version = ".".join(map(str, latest))
        self.latest_version = version
        if not self._manual and version == self._settings.get("skipped_version"):
            self.finished.emit("skipped")
            return
        self.finished.emit("available")
        self.update_available.emit(version, page, notes)
