"""Текст од .docx записник (само стандардна библиотека, без python-docx).

    .venv\\Scripts\\python.exe -m eval.docx_tekst eval/zapisnici/bitola10.docx  -> bitola10.txt

Само eval/ ги чита официјалните записници (правило 1 во CLAUDE.md).
"""
import re
import sys
import zipfile
from xml.etree import ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def tekst(path: str) -> str:
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    lines = []
    for p in root.iter(W + "p"):  # параграфи, вклучувајќи ги и тие во табели
        t = "".join(x.text or "" for x in p.iter(W + "t"))
        t = re.sub(r"\s+", " ", t).strip()
        if t:
            lines.append(t)
    return "\n".join(lines)


if __name__ == "__main__":
    for path in sys.argv[1:]:
        out = path.rsplit(".", 1)[0] + ".txt"
        with open(out, "w", encoding="utf-8") as f:
            f.write(tekst(path) + "\n")
        print(out)
