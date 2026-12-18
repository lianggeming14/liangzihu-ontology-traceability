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


def build(args, note=False):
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
        shutil.copyfile(HERE / ("note.tex" if note else "main.tex"), work / "main.tex")
        if not note:
            for name in ("water.pdf", "spatial.pdf", "overview.png", "interface.png"):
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
        # The first review draft remains available as main.pdf.
        target = HERE / ("note.pdf" if note else "from-sale-to-pond.pdf")
        with tempfile.NamedTemporaryFile(dir=HERE, suffix=".pdf", delete=False) as tmp_pdf:
            tmp_pdf.write((work / "main.pdf").read_bytes())
            staged = Path(tmp_pdf.name)
        try:
            staged.replace(target)
        finally:
            staged.unlink(missing_ok=True)
        print("Built", target)
        if args.preview and not note:
            import fitz  # Optional PyMuPDF dependency for the paper-sized preview.
            with fitz.open(target) as pdf:
                for n, mark in ((2, "Map candidates"), (3, "HAR000013")):
                    captions = [(page, block) for page in pdf for block in page.get_text("blocks")
                                if block[4].startswith(f"Fig. {n}:")]
                    if len(captions) != 1:
                        raise ValueError(f"Check Fig. {n} caption")
                    page, block = captions[0]
                    if not page.search_for(mark) or not 145 < block[3] < 310:
                        raise ValueError(f"Check the position of Fig. {n} before exporting")
                    page.get_pixmap(matrix=fitz.Matrix(3.4, 3.4),
                                    clip=fitz.Rect(41, 44, 571, block[3]+7)).save(HERE / f"figure{n}.png")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--engine", default="tectonic")
    parser.add_argument("--cached", action="store_true", help="Only use cached TeX dependencies")
    parser.add_argument("--preview", action="store_true", help="Render Figures 2 and 3 with PyMuPDF")
    parser.add_argument("--note", action="store_true", help="Also compile the supplemental note")
    options = parser.parse_args()
    build(options)
    if options.note:
        build(options, note=True)
