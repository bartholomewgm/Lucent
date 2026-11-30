"""
Запуск всех тестов: venv\\Scripts\\python.exe tests\\run.py
Каждый test_*.py — отдельный процесс с настоящим окном Lucent (на экране
мелькнут окна — это нормально). В конце — список того, что не прошло.
"""

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def finish(results):
    """Конец теста: итог и код выхода для run.py"""
    from tests.harness import ERRORS, TMP
    import shutil
    failed = results.failed()
    print(f"\nИТОГ «{results.title}»: {len(results.items) - len(failed)} из {len(results.items)}"
          f", исключений: {len(ERRORS)}", flush=True)
    for error in ERRORS[:5]:
        print(error)
    shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(1 if failed or ERRORS else 0)


def main():
    tests = sorted(HERE.glob("test_*.py"))
    if len(sys.argv) > 1:
        tests = [t for t in tests if any(arg in t.stem for arg in sys.argv[1:])]
    summary = []
    for test in tests:
        result = subprocess.run([sys.executable, "-u", "-m", f"tests.{test.stem}"], cwd=HERE.parent,
                                capture_output=True, text=True, encoding="utf-8", errors="replace")
        lines = result.stdout.splitlines()
        for line in lines:
            if line.startswith(("FAIL", "ИТОГ", "#####")) or "Error" in line or line.startswith("Traceback"):
                print(line)
        if result.returncode and not any(line.startswith("ИТОГ") for line in lines):
            print(result.stderr[-3000:])  # упал, не дойдя до итога
        summary.append((test.stem, result.returncode == 0))
    print("\n" + "\n".join(f"{'OK  ' if ok else 'FAIL'}  {stem}" for stem, ok in summary))
    sys.exit(0 if all(ok for _, ok in summary) else 1)


if __name__ == "__main__":
    main()
