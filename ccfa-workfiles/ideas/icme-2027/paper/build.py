"""Compile with a locally supplied, unmodified SPS v1.1 package.

python build.py --template <official ZIP or folder> --engine <tectonic executable>
"""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
CLASS_SHA = "77950d4bb10945d218da497a94db5c880545ee5f0d9358f1cf0fbeac2d74ddc8"
IEEE_SHA = "da751920a317ed318b7b5cd7fa585a6cc7d28502d457856382e9be24b10a3bd7"


def build(args):
    with tempfile.TemporaryDirectory(prefix="sps-build-") as tmp:
        work = Path(tmp)
        for name, expected in (("ieeeconf.cls", CLASS_SHA), ("IEEEtran.cls", IEEE_SHA)):
            if args.template.is_dir():
                content = (args.template / name).read_bytes()
            else:
                with ZipFile(args.template) as z:
                    found, = [f for f in z.namelist() if f.split("/")[-1] == name]
                    content = z.read(found)
            if sha256(content).hexdigest() != expected:
                raise ValueError(f"Check {name} against the IEEE SPS v1.1 template before rebuilding")
            (work / name).write_bytes(content)
        for name in ("main.tex", "water.pdf", "spatial.pdf", "interface.png"):
            shutil.copyfile(HERE / name, work / name)
        # For local XeTeX builds, use the available system font in the scratch
        # directory. Elsewhere main.tex requests TeX Gyre Termes from TeX Live.
        fontdir = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        names = ["times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"]
        if all((fontdir / n).is_file() for n in names):
            for name in names:
                shutil.copyfile(fontdir / name, work / name)
        opts = ["-C"] if args.cached else []
        subprocess.run([args.engine, "-X", "compile", *opts, "--keep-logs", "main.tex"],
                       cwd=work, check=True)
        log = (work / "main.log").read_text(encoding="utf8", errors="replace")
        issues = [t for t in ("Overfull", "undefined references", "Missing character:",
                              "multiply defined", "undefined citations") if t in log]
        if issues:
            raise ValueError("Check typesetting: " + ", ".join(issues))
        shutil.copyfile(work / "main.pdf", HERE / "main.pdf")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--engine", default="tectonic")
    parser.add_argument("--cached", action="store_true", help="Only use cached TeX dependencies")
    build(parser.parse_args())
