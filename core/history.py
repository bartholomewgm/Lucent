"""
Модуль управления историей просмотров (SQLite)
"""

import os
import sqlite3
import sys
from pathlib import Path

from core.media_formats import media_key

if getattr(sys, "frozen", False):
    # Собранное приложение: папка программы может быть только для чтения
    _DB_PATH = Path(os.environ.get("APPDATA", Path.home())) / "Lucent" / "history.db"
else:
    # Запуск из исходников: БД в проекте (путь от корня проекта, а не от CWD)
    _DB_PATH = Path(__file__).resolve().parent.parent / "database" / "history.db"


class HistoryManager:
    """Управление историей просмотров"""

    def __init__(self):
        _DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(str(_DB_PATH))
        self.cursor = self.connection.cursor()
        self.create_table()

    def create_table(self):
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_path TEXT NOT NULL UNIQUE,
                position INTEGER DEFAULT 0,
                last_opened TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Память видео (появилась в 1.2.1): база от прежних версий получает новые колонки
        columns = {row[1] for row in self.cursor.execute("PRAGMA table_info(history)")}
        for name, definition in (("audio_track", "INTEGER DEFAULT -1"),
                                 ("subtitle", "TEXT DEFAULT ''"),
                                 ("speed", "REAL DEFAULT 1.0"),
                                 ("duration", "INTEGER DEFAULT 0"),
                                 ("audio_file", "TEXT DEFAULT ''")):  # озвучка отдельным файлом
            if name not in columns:
                self.cursor.execute(f"ALTER TABLE history ADD COLUMN {name} {definition}")
        self.connection.commit()

    def save_state(self, file_path, audio_track: int, subtitle: str, speed: float, duration: int = 0):
        """Что выбрано у видео: звуковая дорожка, субтитры, скорость, а также длительность —
        для полоски на экране «Продолжить просмотр» (строка уже есть — save_video)"""
        self.cursor.execute(
            "UPDATE history SET audio_track = ?, subtitle = ?, speed = ?, duration = ? WHERE file_path = ?",
            (audio_track, subtitle, speed, duration, media_key(file_path)))
        self.connection.commit()

    def unfinished(self, limit: int = 20) -> list:
        """Недосмотренные видео, последние сверху: [(путь, место, длительность)].
        Досмотренные хранятся с местом 0 — сюда не попадают"""
        self.cursor.execute("""
            SELECT file_path, position, duration FROM history
            WHERE position >= 5000 AND (duration = 0 OR position < duration - 10000)
            ORDER BY last_opened DESC LIMIT ?
        """, (limit,))
        return self.cursor.fetchall()

    def forget(self, file_path):
        """Убрать видео из «Продолжить просмотр»: дальше — с начала"""
        self.cursor.execute("UPDATE history SET position = 0 WHERE file_path = ?", (media_key(file_path),))
        self.connection.commit()

    def get_state(self, file_path) -> tuple:
        """(звуковая дорожка, субтитры, скорость); видео ещё не смотрели — (-1, "", 0)"""
        self.cursor.execute("SELECT audio_track, subtitle, speed FROM history WHERE file_path = ?",
                            (media_key(file_path),))
        row = self.cursor.fetchone()
        return (row[0], row[1] or "", row[2]) if row else (-1, "", 0)

    def save_audio_file(self, file_path, audio_file: str):
        """Выбранная у видео озвучка отдельным файлом (пусто — встроенная дорожка)"""
        self.cursor.execute("UPDATE history SET audio_file = ? WHERE file_path = ?",
                            (audio_file, media_key(file_path)))
        self.connection.commit()

    def get_audio_file(self, file_path) -> str:
        self.cursor.execute("SELECT audio_file FROM history WHERE file_path = ?", (media_key(file_path),))
        row = self.cursor.fetchone()
        return (row[0] or "") if row else ""

    def save_video(self, file_path, position):
        file_path = media_key(file_path)
        self.cursor.execute("""
            UPDATE history
            SET position = ?, last_opened = strftime('%Y-%m-%d %H:%M:%f', 'now')  -- с миллисекундами: порядок «Продолжить просмотр»
            WHERE file_path = ?
        """, (position, file_path))

        if self.cursor.rowcount == 0:
            self.cursor.execute("""
                INSERT INTO history (file_path, position, last_opened)
                VALUES (?, ?, strftime('%Y-%m-%d %H:%M:%f', 'now'))
            """, (file_path, position))

        self.connection.commit()

    def get_position(self, file_path):
        file_path = media_key(file_path)
        self.cursor.execute(
            "SELECT position FROM history WHERE file_path = ?", (file_path,)
        )
        result = self.cursor.fetchone()
        return result[0] if result else 0

    def get_last_video(self):
        self.cursor.execute("""
            SELECT file_path, position FROM history
            ORDER BY last_opened DESC LIMIT 1
        """)
        return self.cursor.fetchone()

    def clear_history(self):
        self.cursor.execute("DELETE FROM history")
        self.connection.commit()

    def close(self):
        self.connection.close()
