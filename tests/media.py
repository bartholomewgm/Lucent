"""
Тестовые видео и субтитры. Создаются ffmpeg-ом (генератор картинки и звука),
кладутся в tests/.media и переиспользуются между запусками.

ffmpeg нужен только для тестов, в приложение он не входит:
    winget install Gyan.FFmpeg
"""

import glob
import os
import shutil
import subprocess
from pathlib import Path

MEDIA = Path(__file__).resolve().parent / ".media"
DURATION = 40  # секунд


def find_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    # winget кладёт ffmpeg сюда, а PATH обновляется только в новых окнах
    pattern = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet", "Packages",
                           "Gyan.FFmpeg*", "ffmpeg-*", "bin", "ffmpeg.exe")
    candidates = sorted(glob.glob(pattern))
    if candidates:
        return candidates[-1]
    raise SystemExit("Для тестов нужен ffmpeg: winget install Gyan.FFmpeg")


def _srt_time(seconds: float) -> str:
    ms = round(seconds * 1000)
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def _write_subtitles():
    """Реплика i — с 2i до 2i+1.5 секунды"""
    ru, en, vtt = [], [], ["WEBVTT", ""]
    ass = ("[Script Info]\nScriptType: v4.00+\n\n[Events]\n"
           "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    for i in range(1, DURATION // 2):
        a, b = i * 2, i * 2 + 1.5
        ru.append(f"{i}\n{_srt_time(a)} --> {_srt_time(b)}\nРусская реплика номер {i}\n<i>вторая строка</i>\n")
        en.append(f"{i}\n{_srt_time(a)} --> {_srt_time(b)}\nEnglish line number {i}\n")
        vtt.append(f"{_srt_time(a).replace(',', '.')} --> {_srt_time(b).replace(',', '.')}\nVTT реплика {i}\n")
        ass += (f"Dialogue: 0,0:00:{a:02}.00,0:00:{a + 1:02}.50,Default,,0,0,0,,"
                + r"{\b1}ASS реплика " + str(i) + r"{\b0}\Nс переносом" + "\n")
    (MEDIA / "ru.srt").write_text("\n".join(ru), encoding="utf-8")
    (MEDIA / "en.srt").write_text("\n".join(en), encoding="utf-8")
    (MEDIA / "ru1251.srt").write_text("\n".join(ru).replace("Русская", "Кириллица 1251"), encoding="cp1251")
    (MEDIA / "styled.ass").write_text(ass, encoding="utf-8")
    (MEDIA / "sub.vtt").write_text("\n".join(vtt), encoding="utf-8")


def ensure_media() -> Path:
    """Создать тестовые файлы, если их ещё нет; вернуть папку с ними"""
    MEDIA.mkdir(exist_ok=True)
    if (MEDIA / "multiaudio.mkv").exists():
        return MEDIA
    ffmpeg = find_ffmpeg()
    _write_subtitles()

    def run(*args):
        subprocess.run([ffmpeg, "-v", "error", "-y", *args], check=True, cwd=MEDIA)

    source = ["-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=30:duration={DURATION}",
              "-f", "lavfi", "-i", f"sine=frequency=440:duration={DURATION}"]
    encode = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "32", "-g", "30", "-pix_fmt", "yuv420p", "-c:a", "aac"]
    run(*source, *encode, "plain.mp4")
    run("-i", "plain.mp4", "-i", "ru.srt", "-i", "en.srt", "-i", "styled.ass",
        "-map", "0:v", "-map", "0:a", "-map", "1", "-map", "2", "-map", "3",
        "-c:v", "copy", "-c:a", "copy", "-c:s:0", "srt", "-c:s:1", "srt", "-c:s:2", "ass",
        "-metadata:s:s:0", "language=rus", "-metadata:s:s:0", "title=Русские",
        "-metadata:s:s:1", "language=eng",
        "-metadata:s:s:2", "language=rus", "-metadata:s:s:2", "title=Со стилями", "embedded.mkv")
    run("-i", "plain.mp4", "-f", "lavfi", "-i", f"sine=frequency=880:duration={DURATION}",
        "-map", "0:v", "-map", "0:a", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
        "-metadata:s:a:0", "language=eng", "-metadata:s:a:1", "language=rus",
        "-metadata:s:a:1", "title=Дубляж", "multiaudio.mkv")
    return MEDIA


if __name__ == "__main__":
    print(ensure_media())
