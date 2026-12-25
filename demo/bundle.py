"""Collect the files that the public demo downloads, before the website is built.

    python -m demo.bundle
"""

import shutil
import zipfile
from importlib.metadata import files
from pathlib import Path

OUT = Path("web/public-demo")
CODE = [
    "api/__init__.py", "api/examples.py", "api/files.py", "api/scoring.py",
    "demo/__init__.py", "demo/browser.py", "streaming/__init__.py", "streaming/messages.py",
    "streaming/scorer.py", "training/__init__.py", "training/calibration.py",
    *sorted(p.as_posix() for p in Path("features").glob("*.py")),
]


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)  # made by this script, never edited by hand
    OUT.mkdir(parents=True)
    shutil.copy("web/public/icon.svg", OUT)
    for name in ("snapshot.json", "model.json", "about.json"):
        shutil.copy(Path("demo/saved") / name, OUT)
    with zipfile.ZipFile(OUT / "python.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for path in CODE:
            archive.write(path)
        # Excel support, which Pyodide does not include. Both are plain Python.
        for package in ("openpyxl", "et_xmlfile"):
            for file in files(package):
                if file.suffix == ".py" or "LICEN" in file.name.upper():
                    archive.write(file.locate(), file.as_posix())
    print(f"Demo files written to {OUT}")


if __name__ == "__main__":
    main()
