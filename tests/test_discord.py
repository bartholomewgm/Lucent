"""Discord Rich Presence: что и как Lucent отправляет в Discord (вместо канала Discord — подделка)"""

import json
import struct
import threading

from tests.harness import Results, copy_media, new_window, wait, wait_for
from tests.run import finish

from core import discord_presence  # noqa: E402
from core.discord_presence import clean_title  # noqa: E402

R = Results("Discord")

R.section("Название")
R.check("Серия: без номера и качества", clean_title("D:/a/Tokyo Revengers - 01 [WEBRip 1920x1080].mkv") == "Tokyo Revengers")
R.check("S02E05", clean_title("D:/a/Show.Name.S02E05.1080p.mkv") == "Show Name")
R.check("Фильм с годом", clean_title("D:/a/Фильм (2019).mkv") == "Фильм")


class FakeDiscord:
    """Канал как у Discord: принимает кадры, на каждый отвечает"""

    def __init__(self):
        self.frames = []
        self._lock = threading.Lock()
        self._replies = b""

    def write(self, data):
        op, length = struct.unpack("<II", data[:8])
        payload = json.loads(data[8:8 + length].decode("utf-8"))
        with self._lock:
            self.frames.append((op, payload))
            reply = json.dumps({"cmd": payload.get("cmd", "DISPATCH"), "evt": "READY" if op == 0 else None}).encode()
            self._replies += struct.pack("<II", 1, len(reply)) + reply

    def read(self, n):
        with self._lock:
            chunk, self._replies = self._replies[:n], self._replies[n:]
        return chunk

    def close(self):
        pass

    def activities(self):
        return [p["args"]["activity"] for op, p in self.frames if op == 1]


discord_presence.DISCORD_CLIENT_ID = "1234567890"
discord_presence.UPDATE_S = 0.3
fake = FakeDiscord()

w = new_window()
w.presence._connect = lambda: (fake.write(struct.pack("<II", 0, 2) + b"{}"), fake.read(1 << 16), fake)[-1]
R.section("Выключено")
video = copy_media("plain.mp4", "Tokyo Revengers - 01 [WEBRip 1920x1080].mp4")
w.load_video(str(video))
wait_for(lambda: w.player.is_ready(), 8000)
wait(800)
R.check("По умолчанию в Discord ничего не уходит", not fake.activities())

R.section("Включено")
w.settings.set("discord_presence", True)
w.player.play()
playing = lambda: [x for x in fake.activities() if "timestamps" in x]  # noqa: E731
R.check("Статус отправлен", wait_for(lambda: playing(), 6000))
a = playing()[-1] if playing() else {}
R.check("Смотрит: название сериала", a.get("type") == 3 and a.get("details") == "Tokyo Revengers", a)
R.check("Серия", a.get("state") == "Серия 1", a.get("state"))
R.check("Время до конца", "timestamps" in a and a["timestamps"]["end"] > a["timestamps"]["start"], a.get("timestamps"))
R.check("Значок Lucent", a.get("assets", {}).get("large_image", "").endswith("icon.png"))

w.player.pause()
R.check("Пауза — тоже в статусе", wait_for(lambda: fake.activities()[-1].get("state") == "Серия 1 · Пауза", 5000),
        fake.activities()[-1] if fake.activities() else None)
R.check("На паузе без отсчёта", "timestamps" not in fake.activities()[-1])

w.settings.set("discord_presence", False)
R.check("Выключили — статус убран", wait_for(lambda: fake.frames and fake.frames[-1][1]["args"]["activity"] is None, 5000),
        fake.frames[-1] if fake.frames else None)
finish(R)
