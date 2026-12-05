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
    # Для MKV с оформленными субтитрами (core/mkv_subs.py): стили, \pos, шрифт из вложения
    styles = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 640\nPlayResY: 360\n\n[V4+ Styles]\n"
              "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
              "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
              "Alignment, MarginL, MarginR, MarginV, Encoding\n"
              "Style: Default,Inter,40,&H0000E1FF,&H000000FF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,3,0,2,10,10,20,1\n"
              "Style: Sign,Inter,28,&H00FFFFFF,&H000000FF,&H00800000,&H00000000,-1,0,0,0,100,100,0,0,1,2,0,8,10,10,10,1\n"
              "\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    dialogue = styles + "".join(
        f"Dialogue: 0,0:00:{i * 2:02}.00,0:00:{i * 2 + 1:02}.50,Default,,0,0,0,,Диалог {i}\n" for i in range(1, DURATION // 2))
    dialogue += "Dialogue: 1,0:00:00.50,0:00:39.00,Sign,,0,0,0,,{\\pos(320,40)}Вывеска\n"
    signs = styles + "Dialogue: 0,0:00:01.00,0:00:39.00,Sign,,0,0,0,,{\\pos(320,300)}Только надпись\n"
    (MEDIA / "dialogue.ass").write_text(dialogue, encoding="utf-8")
    (MEDIA / "signs.ass").write_text(signs, encoding="utf-8")


CHAPTERS_META = """;FFMETADATA1
[CHAPTER]
TIMEBASE=1/1000
START=0
END=3000
title=Previously
[CHAPTER]
TIMEBASE=1/1000
START=3000
END=12000
title=Opening
[CHAPTER]
TIMEBASE=1/1000
START=12000
END=34000
title=Episode
[CHAPTER]
TIMEBASE=1/1000
START=34000
END=40000
title=Ending
"""


def ensure_media() -> Path:
    """Создать недостающие тестовые файлы (уже созданные не трогаем); вернуть папку с ними"""
    MEDIA.mkdir(exist_ok=True)
    wanted = ("plain.mp4", "embedded.mkv", "multiaudio.mkv", "chapters.mkv", "chapters.mp4", "stream.mp4",
              "gradient.mp4", "anime.mp4", "textured.mp4", "dub_880.mka", "dub_660.ac3", "japanese.mkv", "styled.mkv")
    if all((MEDIA / name).exists() for name in wanted):
        return MEDIA
    ffmpeg = find_ffmpeg()
    _write_subtitles()
    (MEDIA / "chapters.txt").write_text(CHAPTERS_META, encoding="utf-8")

    def run(target, *args):
        if not (MEDIA / target).exists():
            subprocess.run([ffmpeg, "-v", "error", "-y", *args, target], check=True, cwd=MEDIA)

    source = ["-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=30:duration={DURATION}",
              "-f", "lavfi", "-i", f"sine=frequency=440:duration={DURATION}"]
    encode = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "32", "-g", "30", "-pix_fmt", "yuv420p", "-c:a", "aac"]
    run("plain.mp4", *source, *encode)
    run("embedded.mkv", "-i", "plain.mp4", "-i", "ru.srt", "-i", "en.srt", "-i", "styled.ass",
        "-map", "0:v", "-map", "0:a", "-map", "1", "-map", "2", "-map", "3",
        "-c:v", "copy", "-c:a", "copy", "-c:s:0", "srt", "-c:s:1", "srt", "-c:s:2", "ass",
        "-metadata:s:s:0", "language=rus", "-metadata:s:s:0", "title=Русские",
        "-metadata:s:s:1", "language=eng",
        "-metadata:s:s:2", "language=rus", "-metadata:s:s:2", "title=Со стилями")
    run("multiaudio.mkv", "-i", "plain.mp4", "-f", "lavfi", "-i", f"sine=frequency=880:duration={DURATION}",
        "-map", "0:v", "-map", "0:a", "-map", "1:a", "-c:v", "copy", "-c:a", "aac",
        "-metadata:s:a:0", "language=eng", "-metadata:s:a:1", "language=rus",
        "-metadata:s:a:1", "title=Дубляж")
    # Главы: «Ранее» 0–3 с, «Заставка» 3–12 с, серия, «Титры» с 34 с
    # Для ссылок: оглавление (moov) в начале, как у видео для интернета. Простой тестовый
    # HTTP-сервер не отдаёт файл кусками, и до moov в конце ffmpeg не дотянется
    run("stream.mp4", "-i", "plain.mp4", "-c", "copy", "-movflags", "+faststart")
    for name in ("chapters.mkv", "chapters.mp4"):
        run(name, "-i", "plain.mp4", "-i", "chapters.txt", "-map_metadata", "1", "-map_chapters", "1", "-c", "copy")
    # Улучшение картинки: тёмный плавный градиент (ступеньки при 8 битах) и таблица с краями
    run("gradient.mp4", "-f", "lavfi", "-i",
        "gradients=s=960x540:c0=0x0a1428:c1=0x1a3050:x0=0:y0=0:x1=960:y1=540:d=20:speed=0[g];"
        "testsrc2=s=320x180:d=20,scale=480:270[t];[g][t]overlay=240:135",
        "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p")
    # Режим для аниме: заливки цветом и тёмные контуры, размытые и пережатые, 640×360
    run("anime.mp4", "-f", "lavfi", "-i",
        "color=c=0x5a8fd0:s=640x360:d=20,format=rgb24,"
        "geq=r='if(lt(abs(hypot(X-320,Y-180)-110),2.2),25,if(lt(hypot(X-320,Y-180),110),235,if(lt(abs(Y-300+0.3*X),2),25,if(gt(Y,300-0.3*X),110,90))))':g='if(lt(abs(hypot(X-320,Y-180)-110),2.2),20,if(lt(hypot(X-320,Y-180),110),190,if(lt(abs(Y-300+0.3*X),2),20,if(gt(Y,300-0.3*X),170,143))))':b='if(lt(abs(hypot(X-320,Y-180)-110),2.2),30,if(lt(hypot(X-320,Y-180),110),150,if(lt(abs(Y-300+0.3*X),2),30,if(gt(Y,300-0.3*X),90,208))))',"
        "gblur=sigma=0.8", "-c:v", "libx264", "-crf", "30", "-pix_fmt", "yuv420p")
    # «Как снятое камерой» для Anime4K «Авто»: мелкая текстура, мягкие переходы, зерно
    run("textured.mp4", "-f", "lavfi", "-i", "mandelbrot=s=640x360:rate=25,noise=alls=12:allf=t",
        "-t", "20", "-c:v", "libx264", "-crf", "23", "-pix_fmt", "yuv420p")
    # Озвучка отдельными файлами (core/external_audio.py): другой тон, чем у plain.mp4 (440 Гц)
    run("dub_880.mka", "-f", "lavfi", "-i", f"sine=frequency=880:duration={DURATION}", "-c:a", "libopus")
    run("dub_660.ac3", "-f", "lavfi", "-i", f"sine=frequency=660:duration={DURATION}", "-c:a", "ac3")
    # Anime4K «Авто»: картинка как снятая камерой, но японская звуковая дорожка — значит, аниме
    run("japanese.mkv", "-i", "textured.mp4", "-f", "lavfi", "-i", f"sine=frequency=500:duration={DURATION}",
        "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-t", "20",
        "-metadata:s:a:0", "language=jpn")
    # Встроенные ASS: «Надписи» (signs), английские srt, «Диалоги» со стилями; шрифт Inter Bold — вложением
    font = Path(__file__).resolve().parent.parent / "resources" / "fonts" / "Inter-Bold.ttf"
    run("styled.mkv", "-i", "plain.mp4", "-i", "signs.ass", "-i", "en.srt", "-i", "dialogue.ass",
        "-attach", str(font), "-metadata:s:t", "mimetype=application/x-truetype-font",
        "-map", "0:v", "-map", "0:a", "-map", "1", "-map", "2", "-map", "3",
        "-c:v", "copy", "-c:a", "copy", "-c:s:0", "ass", "-c:s:1", "srt", "-c:s:2", "ass",
        "-metadata:s:s:0", "language=rus", "-metadata:s:s:0", "title=Надписи",
        "-metadata:s:s:1", "language=eng",
        "-metadata:s:s:2", "language=rus", "-metadata:s:s:2", "title=Диалоги")
    return MEDIA


if __name__ == "__main__":
    print(ensure_media())
