"""Обновление из приложения: окно «Вышла новая версия», загрузка установщика с проверкой
SHA-256, сценарий установки (ждёт выхода Lucent, ставит тихо) и перезапуск на том же видео"""

import base64
import functools
import hashlib
import json
import shutil
import subprocess
import sys
import threading
import time
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

from tests.harness import BOXES, TMP, Results, copy_media, new_window, wait, wait_for  # первым: бэкенд Qt
from tests.run import finish

from PyQt6.QtWidgets import QApplication  # noqa: E402

import core.updater as updater  # noqa: E402
import core.updates as updates  # noqa: E402
from core.version import APP_VERSION  # noqa: E402
from ui.update_dialog import UpdateDialog  # noqa: E402

R = Results("Обновление из приложения")

# Локальный «GitHub»: описание релиза и сам установщик
SITE = TMP / "site"
SITE.mkdir(parents=True, exist_ok=True)
SETUP_BYTES = b"MZ" + bytes(range(256)) * 8000  # ~2 МБ, «exe»
(SITE / "Lucent-Setup.exe").write_bytes(SETUP_BYTES)
(SITE / "not-exe.bin").write_bytes(b"<html>error page</html>")
SHA = hashlib.sha256(SETUP_BYTES).hexdigest()


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_HEAD(self):
        if self.path == "/latest":
            self.send_response(302)
            self.send_header("Location", "/owner/repo/releases/tag/v9.9.1")
            self.end_headers()
        else:
            super().do_HEAD()

    def do_GET(self):
        if self.path in ("/release", "/limited"):
            body = (json.dumps(RELEASE) if self.path == "/release" else '{"message": "rate"}').encode()
            self.send_response(200 if self.path == "/release" else 403)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/redirect-setup":  # как GitHub: файл отдаёт CDN по перенаправлению
            self.send_response(302)
            self.send_header("Location", "/Lucent-Setup.exe")
            self.end_headers()
        else:
            super().do_GET()


server = HTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(SITE)))
threading.Thread(target=server.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{server.server_port}"
RELEASE = {
    "tag_name": "v9.9.0", "html_url": f"{BASE}/owner/repo/releases/tag/v9.9.0",
    "body": "## Новое\n- **Обновление** прямо из приложения\n- [ссылка](https://example.invalid)",
    "assets": [
        {"name": "Lucent-windows.zip", "browser_download_url": f"{BASE}/zip", "digest": "sha256:00"},
        {"name": "Lucent-Setup.exe", "browser_download_url": f"{BASE}/redirect-setup", "digest": "sha256:" + SHA.upper()},
    ],
}

R.section("Установщик из файлов релиза")
R.check("Берётся Setup.exe, а не архив, sha256 из digest",
        updates.setup_asset(RELEASE) == (f"{BASE}/redirect-setup", SHA), updates.setup_asset(RELEASE))
R.check("Без файлов — пусто", updates.setup_asset({}) == ("", "") and updates.setup_asset({"assets": None}) == ("", ""))

checker = updates.UpdateChecker(type("S", (), {"get": lambda self, k: "" if k == "skipped_version" else 0,
                                               "set": lambda self, k, v: None})())
found = []
checker.update_available.connect(lambda v, u, n: found.append((v, u, n)))
updates.API_URL = f"{BASE}/release"
checker.check(manual=True)
R.check("Проверка через API — версия и описание", wait_for(lambda: found, 5000) and found[-1][0] == "9.9.0"
        and "Обновление" in found[-1][2], found)
R.check("…и ссылка на установщик с контрольной суммой",
        checker.setup_url == f"{BASE}/redirect-setup" and checker.setup_sha256 == SHA, (checker.setup_url, checker.setup_sha256))
updates.API_URL, updates.LATEST_URL = f"{BASE}/limited", f"{BASE}/latest"
found.clear()
checker.check(manual=True)
R.check("Лимит API — ссылка на установщик по постоянному адресу",
        wait_for(lambda: found, 5000)
        and checker.setup_url == f"{BASE}/owner/repo/releases/download/v9.9.1/Lucent-Setup.exe"
        and checker.setup_sha256 == "", checker.setup_url)

R.section("Окно новой версии")
real_can_install = updater.can_install
updater.can_install = lambda: True  # как в собранной программе
dialog = UpdateDialog("9.9.0", RELEASE["body"], RELEASE["html_url"], f"{BASE}/redirect-setup", SHA)
dialog.show(); wait(300)
R.check("Заголовок — новая версия, ниже — установленная",
        dialog.title.text() == "Lucent 9.9.0" and APP_VERSION in dialog.subtitle.text(), dialog.subtitle.text())
R.check("Что нового — Markdown: заголовок, жирный, список, ссылка",
        "<h2" in dialog.notes.toHtml() and "font-weight:" in dialog.notes.toHtml()
        and "<li" in dialog.notes.toHtml() and "example.invalid" in dialog.notes.toHtml())
R.check("Кнопка «Установить»", dialog.install_button.text() == "Установить" and dialog.install_button.isEnabled())
R.check("Окно большое, не сообщение", dialog.width() >= 500 and dialog.height() >= 450, dialog.size())
R.check("Полоски загрузки пока нет", not dialog.progress.isVisible())

ready, statuses = [], []
dialog.install_ready.connect(ready.append)
dialog.downloader.progress.connect(lambda got, total: statuses.append(dialog.status.text()))
dialog.install_button.click()
R.check("Во время загрузки — полоска, «Позже» стала «Отмена»",
        dialog.progress.isVisible() and dialog.later_button.text() == "Отмена" and not dialog.install_button.isEnabled())
R.check("Скачано (через перенаправление), сумма сошлась", wait_for(lambda: ready, 8000), dialog.status.text())
R.check("Файл целиком", ready and Path(ready[0]).read_bytes() == SETUP_BYTES)
R.check("Прогресс в МБ: «… из …»", any(" из " in s and "МБ" in s for s in statuses), statuses[-3:])
R.check("Подпись: устанавливаю, перезапуск", "перезапустится" in dialog.status.text(), dialog.status.text())
dialog.close(); wait(100)

# Подменённый файл: сумма не совпала — не запускаем, файл удалён
dialog = UpdateDialog("9.9.0", "", "", f"{BASE}/Lucent-Setup.exe", "ab" * 32)
dialog.show()
ready.clear()
dialog.install_ready.connect(ready.append)
dialog.install_button.click()
R.check("Другая сумма — ошибка, установка не начинается",
        wait_for(lambda: "контрольная сумма" in dialog.status.text(), 8000) and not ready, dialog.status.text())
R.check("Плохой файл удалён", not (updater.DOWNLOAD_DIR / "Lucent-Setup.exe").exists())
R.check("Кнопка — «Повторить», снова доступна",
        dialog.install_button.text() == "Повторить" and dialog.install_button.isEnabled() and not dialog.progress.isVisible())
R.check("Нет описания — ссылка на страницу релиза", "на странице релиза" in dialog.notes.toPlainText())
dialog.close()

# Без суммы (лимит API), но пришла страница ошибки, а не exe
dialog = UpdateDialog("9.9.0", "", "", f"{BASE}/not-exe.bin")
dialog.show()
dialog.install_button.click()
R.check("Не exe — тоже не запускаем", wait_for(lambda: "контрольная сумма" in dialog.status.text(), 8000), dialog.status.text())
dialog.close()

dialog = UpdateDialog("9.9.0", "", "", f"{BASE}/nothing.exe")
dialog.show()
dialog.install_button.click()
R.check("Нет файла — понятная ошибка", wait_for(lambda: "Не удалось скачать" in dialog.status.text(), 8000), dialog.status.text())
dialog.close()

dialog = UpdateDialog("9.9.0", "", "", f"{BASE}/Lucent-Setup.exe")
dialog.show()
dialog.install_button.click()
dialog.later_button.click()
R.check("Отмена загрузки: окно остаётся, кнопки снова доступны",
        dialog.isVisible() and dialog.status.text() == "Загрузка отменена." and dialog.install_button.isEnabled()
        and dialog.later_button.text() == "Позже", dialog.status.text())
wait(300)
R.check("Недокачанный файл удалён", not (updater.DOWNLOAD_DIR / "Lucent-Setup.exe").exists())
dialog.close()

updater.can_install = real_can_install
dialog = UpdateDialog("9.9.0", "", RELEASE["html_url"], f"{BASE}/Lucent-Setup.exe")
R.check("Из исходников — «Скачать» (страница релиза), не установка",
        not dialog.can_install and dialog.install_button.text() == "Скачать")
dialog.close()

R.section("Сценарий установки")
script = updater.install_script(r"C:\Temp\it's\Lucent-Setup.exe", 4242, r"C:\Apps\Lucent\Lucent.exe")
R.check("Ждёт выхода Lucent по PID", "Get-Process -Id 4242" in script and "WaitForExit" in script)
R.check("Тихая установка", all(a in script for a in ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")))
R.check("Апостроф в пути экранирован", r"'C:\Temp\it''s\Lucent-Setup.exe'" in script)
R.check("Потом — открыть Lucent", script.index("Start-Process -FilePath $exe") > script.index("-Wait"))

launched = []
ok = updater.install(r"C:\x\Lucent-Setup.exe", r"C:\x\Lucent.exe", launcher=lambda cmd, **kw: launched.append((cmd, kw)))
decoded = base64.b64decode(launched[0][0][-1]).decode("utf-16-le") if launched else ""
R.check("Скрытый PowerShell со сценарием", ok and launched[0][0][0] == "powershell.exe"
        and "Hidden" in launched[0][0] and "Lucent-Setup.exe" in decoded and str(__import__("os").getpid()) in decoded)
R.check("Без окна консоли", launched and launched[0][1]["creationflags"] & subprocess.CREATE_NO_WINDOW)

# По-настоящему: «установщик» (копия whoami.exe) запускается только после выхода «Lucent» (python со sleep)
real_key = updater.UNINSTALL_KEY
updater.UNINSTALL_KEY = r"HKCU:\Software\Lucent-test-nothing"  # не найти и не запустить настоящий Lucent
fake_setup = TMP / "run" / "Lucent-Setup.exe"
fake_setup.parent.mkdir(parents=True, exist_ok=True)
shutil.copy(r"C:\Windows\System32\whoami.exe", fake_setup)
fake_app = Path(sys.executable).with_name("pythonw.exe")
lucent = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(4)"])
text = updater.install_script(str(fake_setup), lucent.pid, str(fake_app))
updater.UNINSTALL_KEY = real_key
started = time.time()
subprocess.Popen(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                  base64.b64encode(text.encode("utf-16-le")).decode()],
                 creationflags=subprocess.CREATE_NO_WINDOW)
wait(2500)
R.check("Пока Lucent работает — установка ждёт", fake_setup.exists())
R.check("После выхода — установщик отработал и удалён", wait_for(lambda: not fake_setup.exists(), 15000),
        f"{time.time() - started:.1f} с")
lucent.wait()

R.section("Главное окно")
video = copy_media("plain.mp4", "серия.mp4")
w = new_window()
w.load_video(str(video)); wait(1500)
w.updates.setup_url, w.updates.setup_sha256 = f"{BASE}/Lucent-Setup.exe", SHA
w._on_update_available("9.9.0", RELEASE["html_url"], RELEASE["body"])
first = w.update_dialog
R.check("Вместо маленького сообщения — окно обновления", isinstance(first, UpdateDialog) and first.isVisible())
w._on_update_available("9.9.0", RELEASE["html_url"], RELEASE["body"])
R.check("Второй раз — то же окно, не второе", w.update_dialog is first
        and sum(isinstance(x, UpdateDialog) and x.isVisible() for x in QApplication.topLevelWidgets()) == 1)
first.skip_button.click(); wait(200)
R.check("«Пропустить эту версию» — запомнено, окно закрыто",
        w.settings.get("skipped_version") == "9.9.0" and w.update_dialog is None)

calls, quits = [], []
real_install, real_quit = updater.install, QApplication.quit
updater.install = lambda setup: calls.append(setup) or True
QApplication.quit = staticmethod(lambda: quits.append(1))
w._on_update_available("9.9.1", "", "")
w._install_update(str(TMP / "Lucent-Setup.exe"))
wait(300)
R.check("Установка: запущен установщик", calls == [str(TMP / "Lucent-Setup.exe")], calls)
R.check("Видео запомнено для перезапуска", Path(w.settings.get("resume_after_update")) == video,
        w.settings.get("resume_after_update"))
R.check("Окно обновления закрыто, Lucent выходит", quits and not w.isVisible() and w.update_dialog is None)
updater.install, QApplication.quit = real_install, real_quit
R.check("Без сообщений об ошибках", not BOXES, BOXES)
server.shutdown()

finish(R)
