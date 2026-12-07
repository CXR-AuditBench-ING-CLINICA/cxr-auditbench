"""Compile the three manuscript forms using the hash-pinned official template."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path, PurePosixPath
import shutil
import subprocess
from zipfile import ZipFile

TEMPLATE = "60c7efc9db8ac9e8bdb31c550ad4e03cb6f258a878ececc0bc690b6203e45a67"
NAMES = {"main": "Full_Manuscript", "submission": "Submission_Candidate", "supplementary": "Supplementary_Material"}
SOURCE = Path(__file__).resolve().parent


def run(args, work, transcript):
    result = subprocess.run(args, cwd=work, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    transcript.write_bytes(result.stdout)
    result.check_returncode()


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("template", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if sha256(args.template.read_bytes()).hexdigest() != TEMPLATE:
        raise ValueError("The IEEE Access publisher archive does not match the verified SHA256.")
    output = args.output.resolve()
    work = output / "latex-work"
    work.mkdir(parents=True, exist_ok=False)
    with ZipFile(args.template) as archive:
        keep = {".cls", ".bst", ".sty", ".map", ".fd", ".tfm", ".pfb"}
        for entry in archive.namelist():
            name = PurePosixPath(entry).name
            if Path(name).suffix in keep or name in ("logo.png", "notaglinelogo.png", "bullet.png"):
                (work / name).write_bytes(archive.read(entry))
    for name in ("main.tex", "submission.tex", "supplementary.tex", "references.bib"):
        shutil.copyfile(SOURCE / name, work / name)
    for directory in ("sections", "figures", "tables"):
        shutil.copytree(SOURCE / directory, work / directory)
    pdflatex = ["pdflatex", "-interaction=nonstopmode", "-halt-on-error"]
    for job, title in NAMES.items():
        run([*pdflatex, job + ".tex"], work, work / (job + "-pass1.txt"))
        run(["bibtex", job], work, work / (job + "-bibtex.txt"))
        for phase in (2, 3):
            run([*pdflatex, job + ".tex"], work, work / f"{job}-pass{phase}.txt")
        shutil.copyfile(work / (job + ".pdf"), output / ("CXR_AuditBench_IEEE_Access_" + title + ".pdf"))


if __name__ == "__main__":
    main()
