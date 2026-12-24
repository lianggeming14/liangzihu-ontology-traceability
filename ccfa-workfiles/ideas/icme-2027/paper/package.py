"""Bundle and independently rebuild the two ICME delivery archives."""
from argparse import ArgumentParser
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import subprocess
import sys

import fitz
from build import HERE, SOURCES, check_source, compile_document

OVERLEAF = HERE / "overleaf.zip"
FULL = HERE / "From-Sale-to-Pond-ICME2027.zip"
GUIDE = """From Sale to Pond | ICME 2027
================================
from-sale-to-pond.pdf   Anonymous six-page manuscript
source/main.tex         Main LaTeX document
source/refs.bib         BibTeX database for IEEEtran.bst
source/note.tex         One-page supplemental note
supplement.zip          Upload separately as supplementary material
cmt.txt                 Title and abstract for the submission form

To rebuild the manuscript, open the source directory and run
    pdflatex main
    bibtex main
    pdflatex main
    pdflatex main
To build the supplemental note, run pdflatex note twice.
The four PDF figures use embedded Arial and vector graphics. Figure 2
also contains two field photographs. The study uses simulated records.
Both documents enable doubleanonymous with ICME's required author label.
The original SPS v1.1 classes and IEEEtran.bst are included.

Only the manuscript and the separate supplement are intended for review.
This delivery archive and the source files are for the authors.
"""

def archive(files):
    buf = BytesIO()
    with ZipFile(buf,"w") as z:
        for name, data in files.items():
            entry = ZipInfo(name)
            entry.compress_type = ZIP_DEFLATED
            z.writestr(entry, data)
    return buf.getvalue()


def compare_pdf(actual, expected):
    with fitz.open(actual) as left, fitz.open(stream=expected, filetype="pdf") as right:
        if len(left)!=len(right):
            raise ValueError("Page count changed")
        for n,(a,b) in enumerate(zip(left,right),1):
            if a.rect!=b.rect or a.get_text()!=b.get_text() or a.get_pixmap().samples!=b.get_pixmap().samples:
                raise ValueError(f"Rebuilt {actual.name} differs on page {n}")


def verify(data, files, full):
    with TemporaryDirectory(prefix="icme-verify-") as tmp, ZipFile(BytesIO(data)) as z:
        if z.namelist()!=list(files) or z.testzip() is not None:
            raise ValueError("Unexpected archive contents")
        for name,expected in files.items():
            if z.read(name)!=expected:
                raise ValueError(f"Stale entry {name}")
        z.extractall(tmp)
        root = Path(tmp)
        work = root/"source" if full else root
        check_source(work)
        manuscript=compile_document(work,"main")
        compare_pdf(manuscript, ((root if full else HERE)/"from-sale-to-pond.pdf").read_bytes())
        if full:
            with ZipFile(root/"supplement.zip") as supplement:
                compare_pdf(compile_document(work,"note"),supplement.read("note.pdf"))
        print("Independent rebuild passed:", "whole package" if full else "Overleaf source")


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    subprocess.run([sys.executable,"-B",str(HERE/"submission.py"),"--check"],check=True)
    src={f:(HERE/f).read_bytes() for f in SOURCES}
    all_files={"README.txt":GUIDE.encode(), **{n:(HERE/n).read_bytes()
               for n in ("from-sale-to-pond.pdf","supplement.zip","cmt.txt")},
               **{"source/"+f:body for f,body in src.items()},
               "source/note.tex":(HERE/"note.tex").read_bytes()}
    for dst,files in [(OVERLEAF,src),(FULL,all_files)]:
        content=dst.read_bytes() if args.check else archive(files)
        verify(content,files,dst==FULL)
        if not args.check:
            dst.write_bytes(content)
        print(dst.name,len(content),sha256(content).hexdigest())
