"""
Манифесты winget для Lucent: `winget install Lucent`.

    venv\\Scripts\\python.exe winget.py

Берёт версию из core/version.py и собранный dist\\Lucent-Setup.exe, считает его
SHA256 и пишет манифесты в winget\\manifests\\b\\bartholomewgm\\Lucent\\<версия>,
потом проверяет их `winget validate`.

Ссылка на установщик — на релиз GitHub с тегом, равным версии. Поэтому в релиз
нужно выложить ТОТ ЖЕ файл, по которому считали сумму (после пересборки — заново
запустить этот скрипт). Дальше папку с версией отправляют pull request'ом в
https://github.com/microsoft/winget-pkgs (в ту же структуру папок manifests/...).
"""

import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

from core.version import APP_VERSION, GITHUB_REPO

ROOT = Path(__file__).resolve().parent
SETUP = ROOT / "dist" / "Lucent-Setup.exe"
PACKAGE = "bartholomewgm.Lucent"
MANIFEST_VERSION = "1.9.0"
PRODUCT_CODE = "{7C1F4E52-3A9B-4D6E-9A41-5E2B8C0D7F13}_is1"  # AppId из installer/lucent.iss
SCHEMA = "https://aka.ms/winget-manifest.{kind}.1.9.0.schema.json"


def release_on_github(version: str):
    """(ссылка на установщик, тег, его SHA256 у GitHub) из опубликованного релиза версии;
    тег может быть «1.3.0» или «v1.3.0». Релиза нет или нет сети — None"""
    import json
    import urllib.request
    for tag in (version, f"v{version}"):
        request = urllib.request.Request(f"https://api.github.com/repos/{GITHUB_REPO}/releases/tags/{tag}",
                                         headers={"User-Agent": "Lucent-winget"})
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                release = json.load(response)
        except OSError:
            continue
        for asset in release.get("assets", []):
            if asset["name"] == "Lucent-Setup.exe":
                digest = (asset.get("digest") or "").removeprefix("sha256:").upper()
                return asset["browser_download_url"], tag, digest
    return None


def manifests(version: str, sha256: str, url: str, tag: str) -> dict:
    head = f"# yaml-language-server: $schema={{schema}}\n\nPackageIdentifier: {PACKAGE}\nPackageVersion: {version}\n"
    return {
        f"{PACKAGE}.yaml": head.format(schema=SCHEMA.format(kind="version")) + f"""DefaultLocale: ru-RU
ManifestType: version
ManifestVersion: {MANIFEST_VERSION}
""",
        f"{PACKAGE}.installer.yaml": head.format(schema=SCHEMA.format(kind="installer")) + f"""InstallerType: inno
Scope: user
InstallModes:
- interactive
- silent
- silentWithProgress
UpgradeBehavior: install
ProductCode: '{PRODUCT_CODE}'
FileExtensions:
{_extensions()}
Installers:
- Architecture: x64
  InstallerUrl: {url}
  InstallerSha256: {sha256}
ManifestType: installer
ManifestVersion: {MANIFEST_VERSION}
""",
        f"{PACKAGE}.locale.ru-RU.yaml": head.format(schema=SCHEMA.format(kind="defaultLocale")) + f"""PackageLocale: ru-RU
Publisher: bartholomewgm
PublisherUrl: https://github.com/bartholomewgm
PublisherSupportUrl: https://github.com/{GITHUB_REPO}/issues
Author: bartholomewgm
PackageName: Lucent
PackageUrl: https://github.com/{GITHUB_REPO}
License: GPL-3.0
LicenseUrl: https://github.com/{GITHUB_REPO}/blob/main/LICENSE
ShortDescription: Красивый и простой видеоплеер для Windows в стиле Liquid Glass
Description: |-
  Lucent — видеоплеер в стиле Liquid Glass: цвета видео вокруг картинки, мини-плеер поверх окон,
  субтитры и звуковые дорожки, «Продолжить просмотр», следующая серия сериала и пропуск вступления,
  медиакнопки Windows. Русский, украинский и английский интерфейс.
Moniker: lucent
Tags:
- video
- video-player
- media-player
- player
- mkv
- subtitles
ReleaseNotesUrl: https://github.com/{GITHUB_REPO}/releases/tag/{tag}
ManifestType: defaultLocale
ManifestVersion: {MANIFEST_VERSION}
""",
        f"{PACKAGE}.locale.en-US.yaml": head.format(schema=SCHEMA.format(kind="locale")) + f"""PackageLocale: en-US
Publisher: bartholomewgm
PublisherUrl: https://github.com/bartholomewgm
PublisherSupportUrl: https://github.com/{GITHUB_REPO}/issues
Author: bartholomewgm
PackageName: Lucent
PackageUrl: https://github.com/{GITHUB_REPO}
License: GPL-3.0
LicenseUrl: https://github.com/{GITHUB_REPO}/blob/main/LICENSE
ShortDescription: A beautiful, simple video player for Windows in the Liquid Glass style
Description: |-
  Lucent is a Liquid Glass video player: video colours glow around the picture, an always-on-top mini player,
  subtitles and audio tracks, "Continue watching", next episode and skip intro for series,
  Windows media keys. Russian, Ukrainian and English interface.
Tags:
- video
- video-player
- media-player
- player
- mkv
- subtitles
ReleaseNotesUrl: https://github.com/{GITHUB_REPO}/releases/tag/{tag}
ManifestType: locale
ManifestVersion: {MANIFEST_VERSION}
""",
    }


def _extensions() -> str:
    from core.media_formats import VIDEO_EXTENSIONS
    return "\n".join(f"- {ext.lstrip('.')}" for ext in VIDEO_EXTENSIONS)


def main():
    if not SETUP.exists():
        sys.exit("Нет dist\\Lucent-Setup.exe — сначала build.py")
    sha256 = hashlib.sha256(SETUP.read_bytes()).hexdigest().upper()
    published = release_on_github(APP_VERSION)
    if published:
        url, tag, github_sha = published
        if github_sha and github_sha != sha256:
            sys.exit(f"В релизе {tag} другой установщик (SHA256 {github_sha}), чем dist\\Lucent-Setup.exe "
                     f"({sha256}).\nВыложите в релиз этот файл или пересоберите установщик и манифест заново.")
        print(f"Релиз {tag} на GitHub: установщик тот же")
    else:
        tag = APP_VERSION
        url = f"https://github.com/{GITHUB_REPO}/releases/download/{tag}/Lucent-Setup.exe"
        print(f"Релиза {APP_VERSION} на GitHub пока нет: ссылка — на будущий тег {tag}")
    folder = ROOT / "winget" / "manifests" / "b" / "bartholomewgm" / "Lucent" / APP_VERSION
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    for name, text in manifests(APP_VERSION, sha256, url, tag).items():
        (folder / name).write_text(text, encoding="utf-8")
    print(f"Манифесты: {folder}\nSHA256 установщика: {sha256}")
    winget = shutil.which("winget")
    if winget:
        result = subprocess.run([winget, "validate", "--manifest", str(folder)], capture_output=True, text=True,
                                encoding="utf-8", errors="replace")
        print(result.stdout.strip() or result.stderr.strip())
        if result.returncode:
            sys.exit(result.returncode)


if __name__ == "__main__":
    main()
