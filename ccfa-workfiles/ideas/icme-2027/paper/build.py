"""Build the ICME manuscript with SPS v1.1 in doubleanonymous mode and BibTeX.

The bundled classes and style are sufficient. Pass --template with the original
SPS zip or a folder to additionally check this distribution against the original.
"""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from zipfile import ZipFile

import fitz

HERE = Path(__file__).resolve().parent
TEMPLATE = {
    "ieeeconf.cls": "77950d4bb10945d218da497a94db5c880545ee5f0d9358f1cf0fbeac2d74ddc8",
    "IEEEtran.cls": "da751920a317ed318b7b5cd7fa585a6cc7d28502d457856382e9be24b10a3bd7",
    "IEEEtran.bst": "314f0ece704568faf827011bac498650691b2b5ee06320720830e782416d5a5f",
}
PREAMBLE = "25a94e7cbe6f89beca59c57f7aaf4581f1296ac9fb1416a42ac4099b14cdf317"
REVIEW_MODE = r"\documentclass[10pt,doubleanonymous]{ieeeconf}"
ICME_LABEL = r"""\patchcmd{\ieeeconf@printanonymousauthors}{Anonymous submission}{Anonymous ICME Submission}%
  {}{\PackageError{ICME}{Unexpected anonymous author block}{Check the SPS class version}}"""
# Only the two print-resolution photographs from the field-context column.
PHOTOS = {
    "d95d25fd89a68f699494498754dde1220c517dab7eb5624407b80e98593fbe03",
    "db4be64a9215ee1628057b10d8343a22d59b3ad15c8711a2921b481ea5774f0f",
}
FIGURES = ("water.pdf", "figure2.pdf", "figure3.pdf", "entry.pdf")
SOURCES = ("main.tex", "refs.bib", *TEMPLATE, *FIGURES)


def check_photos(doc, expected):
    """Reject unreviewed image resources, missing photos and extra copies."""
    resources = [doc.extract_image(item[0])["image"] for page in doc
                 for item in page.get_images(full=True)]
    if (len(resources) != (2 if expected else 0)
            or (expected and {sha256(b).hexdigest() for b in resources} != PHOTOS)
            or any(b"Exif\x00\x00" in b or b"ns.adobe.com/xap" in b for b in resources)):
        raise ValueError("Unexpected photographic content or metadata")


def check_source(root, original=None):
    for name, checksum in TEMPLATE.items():
        content = (root / name).read_bytes()
        if sha256(content).hexdigest() != checksum:
            raise ValueError(f"Unexpected SPS template file {name}. Use the unmodified files with LF endings.")
        if original:
            if original.is_dir():
                base = (original / name).read_bytes()
            else:
                with ZipFile(original) as z:
                    entry, = [f for f in z.namelist() if f.split("/")[-1] == name]
                    base = z.read(entry)
            if base != content:
                raise ValueError(f"Template mismatch for {name}")
    for name in ("main.tex","note.tex"):
        if name=="note.tex" and not (root / name).exists():
            continue
        src = (root/name).read_text(encoding="utf8")
        head = src.split(r"\title{")[0]
        original_head = head.replace(REVIEW_MODE, r"\documentclass[10pt]{ieeeconf}")
        if head.count(REVIEW_MODE)!=1 or sha256(original_head.encode()).hexdigest() != PREAMBLE:
            raise ValueError(f"{name}: modified SPS preamble")
        if src.count(ICME_LABEL) != 1:
            raise ValueError(f"{name}: ICME anonymous label")
        src = src.replace(ICME_LABEL, "")
        if r"\addauthor{Anonymous ICME Submission}{}" not in src or re.search(
                r"acknowledg|\\(?:vspace|setlength|patchcmd|renewcommand|geometry|bibitem)\b",src,re.I):
            raise ValueError(f"Review layout, author block or bibliography in {name}")
    tex = (root/"main.tex").read_text(encoding="utf8")
    if tuple(re.findall(r"\\includegraphics(?:\[.*?\])?\{(.*?)\}",tex)) != FIGURES:
        raise ValueError("Expected the four standalone PDF figures")
    for name in FIGURES:
        with fitz.open(root/name) as d:
            check_photos(d, name=="figure2.pdf")
            faces = {f[3].split("+")[-1] for f in d[0].get_fonts()}
            if (len(d)!=1 or faces!={"ArialMT", "Arial-BoldMT"} or not d[0].get_drawings()
                    or not d[0].get_text() or not all(d.extract_font(f[0])[-1] for f in d[0].get_fonts())):
                raise ValueError(f"Check vector paths and embedded Arial in {name}")


def compile_document(work, stem, engine="pdflatex", bibtex="bibtex"):
    def run(command):
        proc = subprocess.run(command, cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if proc.returncode:
            raise RuntimeError(proc.stdout.decode(errors="replace")[-2000:])

    latex = [engine, "-no-shell-escape", "-halt-on-error", "-interaction=nonstopmode",
             "-file-line-error", stem + ".tex"]
    run(latex)
    if stem=="main":
        run([bibtex,stem])
        biblog=(work/"main.blg").read_text(errors="replace")
        if "Warning--" in biblog or "Database file #1: refs.bib" not in biblog:
            raise ValueError(biblog[-1400:])
        cited = re.findall(r"\\cite\{(\w+)\}", (work/"main.tex").read_text(encoding="utf8"))
        rendered = re.findall(r"\\bibitem\{(\w+)\}", (work/"main.bbl").read_text(encoding="utf8"))
        if len(rendered)!=12 or rendered!=cited:
            raise ValueError(f"Unexpected BibTeX entries {rendered}")
        run(latex)
    run(latex)
    log = (work/(stem+".log")).read_text(errors="replace")
    errors = [line for line in log.splitlines() if any(word in line for word in
              ("Overfull", "undefined references", "Missing character:", "multiply defined",
               "undefined citations", "LaTeX Warning:", "Rerun to get"))]
    if errors:
        raise ValueError("\n".join(errors))
    filename = work / (stem+".pdf")
    with fitz.open(filename) as doc:
        check_photos(doc, stem=="main")
        if len(doc)!=(6 if stem=="main" else 1):
            raise ValueError(f"{stem}: unexpected page count")
    return filename


def build(args, note=False):
    stem = "note" if note else "main"
    with tempfile.TemporaryDirectory(prefix="icme-sps-") as tmp:
        work = Path(tmp)
        for file in (("note.tex", *TEMPLATE) if note else SOURCES):
            shutil.copyfile(HERE/file,work/file)
        result = compile_document(work,stem,args.engine,args.bibtex)
        target = HERE / ("note.pdf" if note else "from-sale-to-pond.pdf")
        with tempfile.NamedTemporaryFile(dir=HERE, suffix=".pdf", delete=False) as f:
            f.write(result.read_bytes())
            stage = Path(f.name)
        try:
            stage.replace(target)
        finally:
            stage.unlink(missing_ok=True)
        print("Built",target.name)
        if args.preview and not note:
            # PNGs are only for the repository README. LaTeX uses PDF throughout.
            with fitz.open(target) as pdf:
                for n, marker in ((2,"Compare keys"),(3,"HAR000013")):
                    page, box = [(page,block) for page in pdf for block in page.get_text("blocks")
                                 if block[4].startswith(f"Fig. {n}:")][0]
                    if not page.search_for(marker) or not 145 < box[3] < 310:
                        raise ValueError(f"Check placement of Fig. {n}")
                    page.get_pixmap(matrix=fitz.Matrix(3,3),
                                    clip=fitz.Rect(41,44,571,box[3]+7)).save(HERE/f"figure{n}.png")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--template",type=Path,help="Compare bundled files with an original SPS ZIP or folder")
    parser.add_argument("--engine",default="pdflatex",help="pdfLaTeX executable")
    parser.add_argument("--bibtex",default="bibtex")
    parser.add_argument("--preview",action="store_true",help="Refresh the two README thumbnails")
    parser.add_argument("--note",action="store_true",help="Also compile the one-page supplement")
    options = parser.parse_args()
    check_source(HERE,options.template)
    build(options)
    if options.note:
        build(options,note=True)
