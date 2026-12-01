"""Журнал ошибок: запуск, исключения, ошибки Qt и плеера, жёсткое падение процесса"""

import subprocess
import sys

from tests.harness import ROOT, TMP, Results, wait, wait_for
from tests.run import finish

from core import logs  # noqa: E402

R = Results("Журнал ошибок")
logs.setup()
log_file = logs.log_dir() / "lucent.log"
R.check("Журнал рядом с историей (во временной папке теста)", logs.log_dir().is_relative_to(TMP), str(logs.log_dir()))
R.check("Запись о запуске: версии", log_file.exists() and "Lucent" in log_file.read_text(encoding="utf-8"))

try:
    raise RuntimeError("проверка журнала")
except RuntimeError:
    logs.log_exception(*sys.exc_info())
from PyQt6.QtCore import qWarning  # noqa: E402
qWarning("test Qt warning")  # qWarning в PyQt — только латиница
qWarning("Using Qt multimedia with FFmpeg version 7")  # шум — не пишем
wait(100)
text = log_file.read_text(encoding="utf-8")
R.check("Исключение с трассировкой", "RuntimeError: проверка журнала" in text and "Traceback" in text)
R.check("Предупреждение Qt записано, шум — нет", "test Qt warning" in text and "FFmpeg version" not in text)

# Настоящее падение процесса (обращение по нулевому адресу): Python уже не работает,
# след оставляет faulthandler в crash.log
crash_dir = TMP / "crash"
script = (f"import sys; sys.path.insert(0, r'{ROOT}'); from pathlib import Path; import core.history as h; "
          f"h._DB_PATH = Path(r'{crash_dir}') / 'h.db'; from core import logs; logs.setup(); "
          "import ctypes; ctypes.string_at(0)")
result = subprocess.run([sys.executable, "-c", script], capture_output=True, timeout=60)
crash_log = crash_dir / "logs" / "crash.log"
R.check("Процесс действительно упал", result.returncode != 0, str(result.returncode))
R.check("В crash.log — где упал", crash_log.exists() and "fatal exception" in crash_log.read_text(encoding="utf-8").lower()
        and "--- запуск" in crash_log.read_text(encoding="utf-8"),
        crash_log.read_text(encoding="utf-8")[:200] if crash_log.exists() else "нет файла")

# Следующий запуск замечает падение прошлого; после обычного выхода — нет
def next_launch(extra=""):
    probe = (f"import sys; sys.path.insert(0, r'{ROOT}'); from pathlib import Path; import core.history as h; "
             f"h._DB_PATH = Path(r'{crash_dir}') / 'h.db'; from core import logs; logs.setup(); "
             f"print('CRASH' if logs.previous_crash else 'CLEAN'); {extra}")
    return subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, timeout=60).stdout.strip()


R.check("Падение прошлого запуска найдено", next_launch("logs.mark_exit()") == "CRASH")
R.check("После обычного выхода — не падение", next_launch() == "CLEAN")

# Отчёт в Sentry: событие уходит на адрес из DSN, с трассировкой, без домашней папки
import json  # noqa: E402
import threading  # noqa: E402
from http.server import BaseHTTPRequestHandler, HTTPServer  # noqa: E402
from pathlib import Path  # noqa: E402

from core import report  # noqa: E402

received = []


class Sink(BaseHTTPRequestHandler):
    def do_POST(self):
        received.append((self.path, dict(self.headers), self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


server = HTTPServer(("127.0.0.1", 0), Sink)
threading.Thread(target=server.serve_forever, daemon=True).start()
report.SENTRY_DSN = f"http://publickey@127.0.0.1:{server.server_port}/42"
try:
    open(Path.home() / "нет-такого-файла.mkv")
except OSError:
    report.send_exception(*sys.exc_info())
ok = wait_for(lambda: received, 5000)
R.check("Отчёт отправлен", ok)
if ok:
    path, headers, body = received[0]
    lines = body.decode("utf-8").split("\n")
    event = json.loads(lines[2])
    exc = event["exception"]["values"][-1]
    R.check("Адрес и ключ из DSN", path == "/api/42/envelope/" and "sentry_key=publickey" in headers["X-Sentry-Auth"])
    R.check("Тип ошибки, версия, трассировка", exc["type"] == "FileNotFoundError"
            and event["release"].startswith("lucent@") and exc["stacktrace"]["frames"])
    R.check("Домашней папки в отчёте нет", Path.home().name not in body.decode("utf-8")
            and "~" in exc["value"], exc["value"])
received.clear()
report.send_crash("Windows fatal exception: access violation\n  File \"" + str(Path.home()) + "\\x.py\", line 1")
wait_for(lambda: received, 5000)
R.check("Падение прошлого запуска — тоже отчёт", received and json.loads(received[0][2].decode().split("\n")[2])["level"] == "fatal")
server.shutdown()

finish(R)
