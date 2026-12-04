"""
Discord Rich Presence: в профиле Discord — «Смотрит Tokyo Revengers · Серия 7» и сколько осталось.

Discord слушает локальный канал \\\\.\\pipe\\discord-ipc-0…9. Протокол: кадр = op (uint32) +
длина (uint32) + JSON. Сначала рукопожатие (op 0) с client_id приложения из Discord Developer
Portal (DISCORD_CLIENT_ID в core/version.py; пусто — выключено), потом SET_ACTIVITY (op 1).

Всё — в фоновом потоке: Discord может быть не запущен, канал может оборваться — плеер ждать
не должен. Поток отправляет последнее состояние не чаще раза в UPDATE_S секунд (у Discord
ограничение — 5 обновлений за 20 секунд) и переподключается раз в RETRY_S секунд.
"""

import json
import os
import re
import struct
import threading
import time
import uuid
from pathlib import Path

from core import logs
from core.media_formats import display_name
from core.series import parse_episode
from core.version import DISCORD_CLIENT_ID

UPDATE_S = 4
RETRY_S = 15
ICON_URL = "https://bartholomewgm.github.io/Lucent/assets/icon.png"


def clean_title(path: str) -> str:
    """«Tokyo Revengers - 01 [WEBRip 1920x1080].mkv» → «Tokyo Revengers»; не серия — имя без мусора"""
    stem = Path(display_name(path)).stem if not display_name(path).startswith("http") else display_name(path)
    stem = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", stem)
    stem = re.sub(r"[._]+", " ", stem)
    episode = re.search(r"(?i)\bs\d{1,2}\s*e\d{1,3}\b|\b\d{1,2}x\d{1,3}\b|(?:серия|episode|ep)\s*\d+|\s-\s*\d{1,4}\b", stem)
    if episode:
        stem = stem[:episode.start()]
    return re.sub(r"\s{2,}", " ", stem).strip(" -") or display_name(path)


class DiscordPresence:
    def __init__(self):
        self._lock = threading.Lock()
        self._wanted = None        # что показать: dict активности или None — убрать
        self._sent = object()      # последнее отправленное (object() — ещё ничего)
        self._enabled = False
        self._wake = threading.Event()
        self._thread = None

    @property
    def available(self) -> bool:
        return bool(DISCORD_CLIENT_ID) and os.name == "nt"

    def set_enabled(self, on: bool):
        self._enabled = on and self.available
        if self._enabled and self._thread is None:
            self._thread = threading.Thread(target=self._run, name="discord", daemon=True)
            self._thread.start()
        if not on:
            self.clear()

    def show(self, path: str, playing: bool, position_ms: int, duration_ms: int, speed: float, labels: dict):
        """Что сейчас играет. labels — переведённые подписи: episode («Серия {}»), season_episode, paused"""
        details = clean_title(path)
        episode = parse_episode(display_name(path))
        state = ""
        if episode:
            season, number = episode
            state = labels["season_episode"].format(season, number) if season > 1 else labels["episode"].format(number)
        activity = {
            "type": 3,  # «Смотрит»
            "details": details[:128],
            "assets": {"large_image": ICON_URL, "large_text": "Lucent"},
        }
        if not playing:
            state = f"{state} · {labels['paused']}" if state else labels["paused"]
        elif duration_ms > 0:
            now = time.time()
            left = max(0.0, (duration_ms - position_ms) / 1000 / max(speed, 0.1))
            activity["timestamps"] = {"start": int(now - position_ms / 1000), "end": int(now + left)}
        if state:
            activity["state"] = state[:128]
        with self._lock:
            self._wanted = activity
        self._wake.set()

    def clear(self):
        with self._lock:
            self._wanted = None
        self._wake.set()

    # ----- поток -----

    def _run(self):
        pipe = None
        while True:
            self._wake.wait(UPDATE_S)
            self._wake.clear()
            with self._lock:
                wanted = self._wanted if self._enabled else None
            if wanted == self._sent and pipe is not None:
                continue
            try:
                if pipe is None:
                    if wanted is None:
                        continue  # нечего показывать — и подключаться незачем
                    pipe = self._connect()
                self._send(pipe, 1, {"cmd": "SET_ACTIVITY", "nonce": str(uuid.uuid4()),
                                     "args": {"pid": os.getpid(), "activity": wanted}})
                self._read(pipe)
                self._sent = wanted
                time.sleep(UPDATE_S)  # не чаще: у Discord лимит на обновления
            except OSError:
                # Discord не запущен или закрылся — тихо попробуем позже
                if pipe is not None:
                    try:
                        pipe.close()
                    except OSError:
                        pass
                pipe = None
                self._sent = object()
                time.sleep(RETRY_S)
            except Exception:  # не повод ронять плеер
                logs.log.exception("Discord: не удалось обновить статус")
                time.sleep(RETRY_S)

    def _connect(self):
        last = None
        for n in range(10):
            try:
                pipe = open(rf"\\.\pipe\discord-ipc-{n}", "r+b", buffering=0)
            except OSError as error:
                last = error
                continue
            self._send(pipe, 0, {"v": 1, "client_id": DISCORD_CLIENT_ID})
            self._read(pipe)
            logs.log.info("Discord: подключено (discord-ipc-%d)", n)
            return pipe
        raise last or OSError("Discord не найден")

    @staticmethod
    def _send(pipe, op: int, payload: dict):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        pipe.write(struct.pack("<II", op, len(data)) + data)

    @staticmethod
    def _read(pipe) -> dict:
        header = pipe.read(8)
        if len(header) < 8:
            raise OSError("Discord закрыл канал")
        op, length = struct.unpack("<II", header)
        body = pipe.read(length)
        reply = json.loads(body.decode("utf-8")) if body else {}
        if op == 2:  # Discord закрывает соединение (например, неверный client_id)
            raise OSError(f"Discord отказал: {reply}")
        if reply.get("evt") == "ERROR":
            logs.log.warning("Discord: %s", reply.get("data"))
        return reply
