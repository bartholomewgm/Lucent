"""Мышь, меню по правому клику, снимок кадра, плейлист, превью, ссылки, обновления"""

import functools
import json
import threading
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

from tests.harness import BOXES, MEDIA, TMP, Results, copy_media, new_window, wait, wait_for  # первым: бэкенд Qt
from tests.run import finish

from PyQt6.QtCore import QModelIndex, QPoint, QPointF, Qt  # noqa: E402
from PyQt6.QtGui import QImage, QMouseEvent, QWheelEvent  # noqa: E402
from PyQt6.QtWidgets import QApplication, QMenu  # noqa: E402

import core.updates as updates  # noqa: E402
import ui.main_window as main_window  # noqa: E402

R = Results("Мышь, снимок, плейлист, превью, ссылки, обновления")

# Локальный «интернет»: тестовые видео и поддельный ответ GitHub
RELEASE = {"tag_name": "v9.9.0", "html_url": "https://example.invalid/r", "body": "## Новое\n- **всё**"}


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_HEAD(self):
        if self.path == "/latest":  # как github.com/…/releases/latest
            self.send_response(302)
            self.send_header("Location", "/owner/repo/releases/tag/v9.9.1")
            self.end_headers()
        else:
            super().do_HEAD()

    def do_GET(self):
        if self.path == "/limited":  # API GitHub, когда лимит 60 запросов в час кончился
            body = b'{"message": "API rate limit exceeded"}'
            self.send_response(403)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/release":
            body = json.dumps(RELEASE).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            super().do_GET()


server = HTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=str(MEDIA)))
threading.Thread(target=server.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{server.server_port}"

snapshots = TMP / "pictures"
main_window.QStandardPaths.writableLocation = staticmethod(lambda _kind: str(snapshots))  # не в «Изображения»

a, b, c = copy_media("plain.mp4", "a.mp4"), copy_media("plain.mp4", "b.mp4"), copy_media("plain.mp4", "c.mp4")
w = new_window()
qp, pl = w.player.player, w.player
vc = w.video_container
queue = lambda: [Path(p).name if "://" not in p else p for p in w.playlist.video_files]


def click(widget, double=False):
    center = QPointF(widget.width() / 2, widget.height() / 2)
    glob = QPointF(widget.mapToGlobal(center.toPoint()))
    for kind in ((QMouseEvent.Type.MouseButtonPress, QMouseEvent.Type.MouseButtonRelease,
                  QMouseEvent.Type.MouseButtonDblClick, QMouseEvent.Type.MouseButtonRelease) if double
                 else (QMouseEvent.Type.MouseButtonPress, QMouseEvent.Type.MouseButtonRelease)):
        QApplication.sendEvent(widget, QMouseEvent(kind, center, glob, Qt.MouseButton.LeftButton,
                                                   Qt.MouseButton.LeftButton if "Press" in kind.name or "Dbl" in kind.name
                                                   else Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))


R.section("Мышь над видео")
w.open_files([str(a), str(b), str(c)])
wait_for(lambda: pl.is_playing() and pl.duration() > 0)
click(vc); wait(QApplication.doubleClickInterval() + 250)
R.check("Клик — пауза", not pl.is_playing())
click(vc); wait(QApplication.doubleClickInterval() + 250)
R.check("Ещё клик — играет", pl.is_playing())
click(vc, double=True); wait(QApplication.doubleClickInterval() + 600)
R.check("Двойной клик — полный экран, а не пауза", w.isFullScreen() and pl.is_playing())
w.toggle_fullscreen(); wait(800)
w.settings.set("click_to_pause", False)
click(vc); wait(QApplication.doubleClickInterval() + 250)
R.check("Пауза по клику выключена в настройках — играет", pl.is_playing())
w.settings.set("click_to_pause", True)
w.controls.volume_slider.setValue(50)
center = QPointF(vc.width() / 2, vc.height() / 2)
QApplication.sendEvent(vc, QWheelEvent(center, QPointF(vc.mapToGlobal(center.toPoint())), QPoint(), QPoint(0, 240),
                                       Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                                       Qt.ScrollPhase.NoScrollPhase, False))
R.check("Колесо вверх на 2 щелчка — громкость +10", w.controls.volume_slider.value() == 60, str(w.controls.volume_slider.value()))

R.section("Меню по правому клику")
seen = []
original_exec = QMenu.exec
QMenu.exec = lambda self, *args: seen.append([a.text() for a in self.actions()])
w._show_video_menu(QPoint(100, 100))
QMenu.exec = original_exec
items = seen[-1] if seen else []
R.check("Пункты на месте", all(any(t.startswith(x) for t in items) for x in ("Снимок кадра", "Открыть ссылку", "Полный экран", "Мини-плеер", "Свойства")), str(items))

R.section("Снимок кадра")
qp.setPosition(12000); wait(800)
w.take_snapshot(); wait(200)
shot = Path(w.last_snapshot) if w.last_snapshot else None
R.check("Снимок сохранён в «Изображения\\Lucent»", shot and shot.exists() and shot.parent == snapshots / "Lucent", str(shot))
image = QImage(str(shot)) if shot else QImage()
R.check("В исходном размере видео (640×360)", image.width() == 640 and image.height() == 360, f"{image.width()}×{image.height()}")
w.take_snapshot()
R.check("Второй снимок — новое имя, не поверх первого", Path(w.last_snapshot) != shot and len(list((snapshots / "Lucent").glob("*.png"))) == 2)

R.section("Плейлист")
w.playlist.model().moveRow(QModelIndex(), 0, QModelIndex(), 3); wait(100)
R.check("Перетаскивание меняет порядок", queue() == ["b.mp4", "c.mp4", "a.mp4"], str(queue()))
w.next_video(); wait_for(lambda: Path(w.current_file_path).name == "b.mp4")
R.check("«Следующее» — по новому порядку (после a — конец, не b)", Path(w.current_file_path).name == "a.mp4", w.current_file_path)
w.playlist.shuffle(w.current_file_path)
R.check("Перемешать: играющее — первым, все на месте", queue()[0] == "a.mp4" and sorted(queue()) == ["a.mp4", "b.mp4", "c.mp4"], str(queue()))
w._clear_queue()
R.check("Очистить: осталось только играющее", queue() == ["a.mp4"], str(queue()))
w.open_files([str(b), str(c)]); wait_for(lambda: Path(w.current_file_path).name == "b.mp4")
order = queue()
w.close(); wait(400)
w = new_window()
R.check("Очередь та же после перезапуска", queue() == order, f"{order} -> {queue()}")
qp, pl, vc = w.player.player, w.player, w.video_container

R.section("Превью над полосой перемотки")
w.load_video(str(a)); wait_for(lambda: pl.duration() > 0)
slider = w.controls.position_slider
slider.hovered.emit(20000, slider.mapToGlobal(QPoint(slider.width() // 2, 0)).x())
R.check("Превью показано, время 0:20", w.seek_preview.isVisible() and w.seek_preview._time == "0:20")
R.check("Кадр получен", wait_for(lambda: w.seek_preview._image is not None, 4000))
R.check("Превью над полосой", w.seek_preview.geometry().bottom() < slider.mapToGlobal(QPoint(0, 0)).y())
slider.hover_left.emit()
R.check("Мышь ушла — превью скрыто", not w.seek_preview.isVisible())

R.section("Видео по ссылке")
url = f"{BASE}/stream.mp4"
w.load_video(url)
R.check("Пока ссылка открывается — индикатор загрузки", vc.rootObject().property("loading"))
R.check("Ссылка открылась и видео идёт (позиция движется, не только «играет»)",
        wait_for(lambda: qp.position() > 1500, 10000), f"pos={qp.position()} {qp.errorString()}")
R.check("Видео пошло — индикатор погас", wait_for(lambda: not vc.rootObject().property("loading"), 2000))
R.check("Название — из адреса, вместо размера — сайт",
        w.controls.title_label.text() == "stream" and "127.0.0.1" in w.controls.subtitle_label.text(),
        f"{w.controls.title_label.text()} | {w.controls.subtitle_label.text()}")
R.check("Ссылка в очереди как есть", url in w.playlist.video_files)
slider.hovered.emit(10000, slider.mapToGlobal(QPoint(10, 0)).x())
R.check("Превью для ссылки — только время, без кадра", w.seek_preview.isVisible() and w.seek_preview._source is None)
slider.hover_left.emit()
qp.setPosition(18000); wait(800)
w.load_video(str(b)); wait_for(lambda: pl.duration() > 0 and Path(w.current_file_path).name == "b.mp4")
w.load_video(url)
R.check("Ссылка продолжается с места остановки", wait_for(lambda: abs(qp.position() - 18000) < 3000, 8000), str(qp.position()))
BOXES.clear()
w.load_video(f"{BASE}/nothing-here.mp4"); wait(2500)
R.check("Нерабочая ссылка — сообщение об ошибке", any(kind == "critical" for kind, _ in BOXES), str(BOXES))

R.section("Обновления")
R.check("Разбор версий", updates.parse_version("v1.2") == (1, 2, 0) and updates.parse_version("Lucent 2.10.3") == (2, 10, 3)
        and updates.parse_version("x") == ())
updates.API_URL = f"{BASE}/release"
found, results = [], []
w.updates.update_available.connect(lambda v, u, n: found.append(v))
w.updates.finished.connect(results.append)
w.settings.set("check_updates", True); w.settings.set("last_update_check", 0)
w.updates.check_if_due()
R.check("Новая версия найдена", wait_for(lambda: found == ["9.9.0"], 5000), f"{found} {results}")
w.updates.check_if_due(); wait(500)
R.check("Повторно в тот же день не проверяет", len(results) == 1, str(results))
w.settings.set("skipped_version", "9.9.0"); w.settings.set("last_update_check", 0)
w.updates.check_if_due(); wait_for(lambda: len(results) == 2, 5000)
R.check("Пропущенная версия — молчит", results[-1] == "skipped" and found == ["9.9.0"], str(results))
RELEASE["tag_name"] = "1.0.0"
w.updates.check(manual=True); wait_for(lambda: len(results) == 3, 5000)
R.check("Версия старее — «последняя версия»", results[-1] == "latest", str(results))
# Лимит API кончился (403) — версия из перенаправления страницы последнего релиза
updates.API_URL = f"{BASE}/limited"
updates.LATEST_URL = f"{BASE}/latest"
found.clear()
links = []
w.updates.update_available.connect(lambda v, u, n: links.append(u))
w.updates.check(manual=True); wait_for(lambda: len(results) == 4, 5000)
R.check("Лимит API — версия всё равно найдена", results[-1] == "available" and found == ["9.9.1"], f"{found} {results}")
R.check("…и ссылка на её страницу", links and links[-1].endswith("/releases/tag/v9.9.1"), str(links))
updates.LATEST_URL = f"{BASE}/nothing"
w.updates.check(manual=True); wait_for(lambda: len(results) == 5, 5000)
R.check("Нет ни API, ни страницы — ошибка, а не «последняя»", results[-1] == "error", str(results))
w.close()
server.shutdown()

finish(R)
