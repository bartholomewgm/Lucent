"""Журнал ошибок: запуск, исключения, ошибки Qt и плеера, жёсткое падение процесса"""

import subprocess
import sys

from tests.harness import ROOT, TMP, Results, wait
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

finish(R)
