"""Build proposed patches together without touching the checked-out Sail files."""
from pathlib import Path
import shutil
import subprocess

from engine import WORK, call

EXPERIMENT = WORK / "experiment"


def build():
    EXPERIMENT.mkdir(exist_ok=True)
    inputs = Path("sail_files").read_text().split() + [
        "sail_files", "armV8_extras.v", "dune-project", "dune", "coq-sail-small-arm.opam"]
    for src in inputs:
        shutil.copyfile(src, EXPERIMENT / src)
    for p in sorted(Path("tests/patches").glob("*.patch")):
        call("patch", "--batch", "--fuzz=0", "-p1", data=p.read_bytes(), cwd=EXPERIMENT)
    subprocess.run(["dune", "build", "--root", "."], cwd=EXPERIMENT, check=True)


if __name__ == "__main__":
    build()
