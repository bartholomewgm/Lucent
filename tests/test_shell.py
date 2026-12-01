"""«Открыть папку с файлом»: Проводник открывает нужную папку и выделяет файл — даже с пробелами,
кириллицей и «#» в имени (через explorer /select,… такой путь открывал «Документы»)"""

import shutil
import subprocess

from tests.harness import MEDIA, TMP, Results, wait
from tests.run import finish

from core.shell import reveal_file  # noqa: E402

R = Results("Показать файл в Проводнике")
folder = TMP / "Папка с пробелами"
folder.mkdir(parents=True, exist_ok=True)
video = folder / "Непобедимая Химера - STALKER Anomaly Anthology Пространственная аномалия #2.mp4"
shutil.copy(MEDIA / "plain.mp4", video)

R.check("Функция сообщает об успехе", reveal_file(str(video)))
wait(2000)
# Какое окно Проводника открылось и что в нём выделено; окно сразу закрываем
script = (
    "$shell = New-Object -ComObject Shell.Application; "
    "foreach ($w in $shell.Windows()) { "
    f"  if ($w.Document.Folder.Self.Path -eq '{folder}') {{ "
    "    'SELECTED:' + ((@($w.Document.SelectedItems() | ForEach-Object { $_.Name })) -join '|'); $w.Quit() } }"
)
out = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, timeout=30,
                     encoding="utf-8", errors="replace").stdout
R.check("Открылась папка файла", "SELECTED:" in out, out.strip()[:200])
R.check("Выделен именно этот файл", f"SELECTED:{video.name}" in out, out.strip()[:200])

finish(R)
