"""
Какие файлы плеер считает видео. Единый список для окна выбора файла,
перетаскивания, папки-плейлиста и установщика («Открыть с помощью»).
Декодирует их FFmpeg из состава Qt — он читает все эти контейнеры.
"""

from pathlib import Path

VIDEO_EXTENSIONS = (
    ".mp4", ".m4v", ".mov", ".3gp", ".3g2", ".mkv", ".webm",
    ".avi", ".divx", ".wmv", ".asf", ".flv", ".f4v",
    ".mpg", ".mpeg", ".mpe", ".m1v", ".m2v", ".vob",
    ".ts", ".mts", ".m2ts", ".ogv", ".ogm",
    ".rm", ".rmvb", ".dv", ".mxf",
)

FILE_FILTER_PATTERNS = " ".join(f"*{ext}" for ext in VIDEO_EXTENSIONS)


URL_SCHEMES = ("http://", "https://", "rtsp://", "rtmp://", "mms://", "udp://", "srt://")


def is_url(source) -> bool:
    """Ссылка на видео в сети (не файл на диске)"""
    return str(source).lower().startswith(URL_SCHEMES)


def media_key(source) -> str:
    """Как запоминать видео (очередь, история): файл — полный путь, ссылка — как есть.
    Path(ссылка).resolve() превратил бы её в бессмысленный путь на диске"""
    return str(source) if is_url(source) else str(Path(source).resolve())


def display_name(source) -> str:
    """Подпись видео: имя файла без расширения; у ссылки — последняя часть адреса"""
    if is_url(source):
        from urllib.parse import unquote, urlsplit
        parts = urlsplit(str(source))
        last = unquote(parts.path.rstrip("/").rsplit("/", 1)[-1])
        return Path(last).stem if last else parts.netloc
    return Path(source).stem


def is_video(path) -> bool:
    """Видео ли это по расширению. Картинки, документы и прочее плеер не принимает.
    Ссылку проверить по расширению нельзя (у потоков его нет) — её принимаем"""
    return is_url(path) or Path(path).suffix.lower() in VIDEO_EXTENSIONS
