"""
Отчёты об ошибках.

- send_exception / send_crash — отчёт в Sentry (SENTRY_DSN в core/version.py; пусто — не
  отправляем). Без sentry-sdk: событие — один JSON по HTTP, в фоновом потоке. В отчёт
  идёт только трассировка и версии; домашняя папка в путях заменяется на «~».
- report_problem — «Сообщить о проблеме»: заявка (issue) на GitHub с заготовкой текста и
  открытая папка журнала, откуда пользователь сам перетащит lucent.log и crash.log.
"""

import json
import platform
import re
import sys
import threading
import traceback
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QDesktopServices

from core import logs
from core.i18n import tr
from core.version import APP_VERSION, GITHUB_REPO, SENTRY_DSN

# C:\Users\Имя, C:/Users/Имя и C:\\Users\\Имя (так пути выглядят внутри repr в тексте ошибок)
_HOME = re.compile(r"[A-Za-z]:(\\\\|\\|/)Users\1[^\\/'\"\r\n]+", re.IGNORECASE)


def _scrub(text: str) -> str:
    """Имя пользователя Windows не должно уходить вместе с путями"""
    return _HOME.sub("~", text) if text else text


def _frames(tb) -> list[dict]:
    frames = []
    for frame in traceback.extract_tb(tb):
        frames.append({
            "filename": _scrub(frame.filename),
            "function": frame.name,
            "lineno": frame.lineno,
            "context_line": frame.line or "",
            # Свой код — то, что не из библиотек
            "in_app": "site-packages" not in frame.filename and "Lib" not in Path(frame.filename).parts,
        })
    return frames


def _event(level: str, **fields) -> dict:
    return {
        "event_id": uuid.uuid4().hex,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "platform": "python",
        "level": level,
        "release": f"lucent@{APP_VERSION}",
        "environment": "app" if getattr(sys, "frozen", False) else "source",
        "contexts": {
            "os": {"name": "Windows", "version": platform.version()},
            "runtime": {"name": "Python", "version": platform.python_version()},
        },
        **fields,
    }


def exception_event(kind, value, tb) -> dict:
    values = []
    # Цепочка «During handling… another exception occurred»: Sentry ждёт от старой к новой
    seen = set()
    while value is not None and id(value) not in seen:
        seen.add(id(value))
        values.append({"type": type(value).__name__, "module": type(value).__module__,
                       "value": _scrub(str(value)), "stacktrace": {"frames": _frames(value.__traceback__)}})
        value = value.__cause__ or value.__context__
    if not values:
        values.append({"type": kind.__name__, "value": "", "stacktrace": {"frames": _frames(tb)}})
    return _event("error", exception={"values": values[::-1]})


def crash_event(text: str) -> dict:
    """Жёсткое падение прошлого запуска — текст faulthandler из crash.log"""
    first = next((line for line in text.splitlines() if "fatal" in line.lower()), "Падение процесса")
    return _event("fatal", message={"formatted": _scrub(first.strip())},
                  extra={"crash_log": _scrub(text[-8000:])}, fingerprint=[first.strip()])


def _post(event: dict):
    try:
        parts = urlsplit(SENTRY_DSN)
        project = parts.path.strip("/")
        url = f"{parts.scheme}://{parts.hostname}{f':{parts.port}' if parts.port else ''}/api/{project}/envelope/"
        body = "\n".join((
            json.dumps({"event_id": event["event_id"], "dsn": SENTRY_DSN}),
            json.dumps({"type": "event"}),
            json.dumps(event, ensure_ascii=False),
        )).encode("utf-8")
        request = urllib.request.Request(url, data=body, method="POST", headers={
            "Content-Type": "application/x-sentry-envelope",
            "X-Sentry-Auth": f"Sentry sentry_version=7, sentry_key={parts.username}, "
                             f"sentry_client=lucent/{APP_VERSION}",
        })
        urllib.request.urlopen(request, timeout=10).close()
    except Exception as error:  # нет сети и т. п. — не мешаем работе
        logs.log.warning("Отчёт об ошибке не отправлен: %s", error)


def can_send() -> bool:
    return bool(SENTRY_DSN)


def _send(event: dict):
    if can_send():
        threading.Thread(target=_post, args=(event,), daemon=True).start()


def send_exception(kind, value, tb):
    _send(exception_event(kind, value, tb))


def send_crash(text: str):
    _send(crash_event(text))


def issue_url(details: str = "") -> str:
    body = "\n\n".join(part for part in (
        f"**{tr('Что случилось')}:**\n",
        f"**{tr('Как повторить')}:**\n",
        details and f"```\n{_scrub(details)[-3000:]}\n```",  # хвост трассировки: ссылка не должна быть огромной
        "---",
        f"Lucent {APP_VERSION} · Windows {platform.version()}",
        tr("Журнал: перетащите сюда файлы lucent.log и crash.log из открывшейся папки"),
    ) if part)
    return f"https://github.com/{GITHUB_REPO}/issues/new?" + urlencode({"body": body})


def open_log_folder():
    folder = logs.log_dir()
    folder.mkdir(parents=True, exist_ok=True)
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))


def report_problem(details: str = ""):
    """Открыть папку журнала и страницу новой заявки на GitHub"""
    open_log_folder()
    QDesktopServices.openUrl(QUrl(issue_url(details)))
