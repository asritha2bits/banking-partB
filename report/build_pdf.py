"""Build report.pdf from report/report.md: Times New Roman, black text, justified, A4.

    python report/build_pdf.py            # writes report/report.html and report.pdf (repo root)

Markdown -> HTML with markdown-it-py, then the HTML is printed to PDF by headless Microsoft Edge or
Google Chrome (whichever is installed). HTML comments in the Markdown (drafting notes) are dropped.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "report" / "report.md"
HTML = ROOT / "report" / "report.html"
PDF = ROOT / "report.pdf"

CSS = """
@page { size: A4; margin: 18mm 17mm 18mm 17mm; }
* { color: #000 !important; background: #fff !important; }
html { font-family: "Times New Roman", Times, serif; font-size: 11pt; line-height: 1.32; }
body { margin: 0; text-align: justify; hyphens: auto; }
.titleblock { text-align: center; margin-bottom: 10pt; }
.titleblock .t { font-size: 16pt; font-weight: bold; }
.titleblock .s { font-size: 11.5pt; margin-top: 3pt; }
.titleblock .a { font-size: 11pt; margin-top: 3pt; }
h1 { font-size: 13.5pt; margin: 13pt 0 4pt; border-bottom: 0.6pt solid #000; padding-bottom: 1pt;
     page-break-after: avoid; }
h2 { font-size: 11.5pt; margin: 9pt 0 3pt; page-break-after: avoid; }
p { margin: 0 0 5pt; }
ul, ol { margin: 0 0 5pt; padding-left: 16pt; }
li { margin-bottom: 1.5pt; }
table { border-collapse: collapse; width: 100%; margin: 4pt 0 7pt; font-size: 9.5pt;
        page-break-inside: avoid; text-align: left; }
th, td { border: 0.5pt solid #000; padding: 2pt 4pt; vertical-align: top; }
th { font-weight: bold; }
td.num, th.num { text-align: right; }
code { font-family: "Courier New", Courier, monospace; font-size: 9pt; }
pre { font-family: "Courier New", Courier, monospace; font-size: 8.5pt; line-height: 1.2;
      border: 0.5pt solid #000; padding: 4pt 6pt; margin: 4pt 0 7pt; white-space: pre;
      page-break-inside: avoid; text-align: left; }
pre code { font-size: inherit; }
a { text-decoration: none; }
"""


def front_matter(md: str) -> tuple[dict[str, str], str]:
    meta: dict[str, str] = {}
    m = re.match(r"^---\n(.*?)\n---\n", md, re.S)
    if m:
        for line in m.group(1).splitlines():
            k, _, v = line.partition(":")
            meta[k.strip()] = v.strip().strip('"')
        md = md[m.end():]
    return meta, md


def main() -> None:
    meta, body = front_matter(SRC.read_text(encoding="utf-8"))
    body = re.sub(r"<!--.*?-->", "", body, flags=re.S)  # drafting notes never reach the PDF
    html_body = MarkdownIt("commonmark").enable("table").render(body)
    # right-align table cells that hold only a number, $ amount, percentage or count like 23/24
    html_body = re.sub(r"<td>([\s$]*[\d.,]+\s*(?:%|/\s*\d+)?)</td>", r'<td class="num">\1</td>', html_body)
    # keep model names on one line in narrow table columns (non-breaking hyphen, U+2011)
    for name in ("deepseek-r1", "gpt-oss-20b", "qwen3-14b"):
        html_body = re.sub(rf"(<td[^>]*>(?:<strong>)?){re.escape(name)}(?=(?:</strong>)?</td>)",
                           lambda m, n=name: m.group(1) + n.replace("-", "‑"), html_body)
    title = "".join(
        f'<div class="{c}">{meta[k]}</div>' for k, c in (("title", "t"), ("subtitle", "s"), ("author", "a"),
                                                         ("date", "a")) if meta.get(k))
    HTML.write_text(f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>{meta.get('title', 'Report')}</title><style>{CSS}</style></head>
<body><div class="titleblock">{title}</div>{html_body}</body></html>""", encoding="utf-8")

    browsers = [shutil.which(n) for n in ("msedge", "chrome")] + [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]
    exe = next((b for b in browsers if b and Path(b).exists()), None)
    if not exe:
        sys.exit(f"wrote {HTML}; no Edge/Chrome found - open it in a browser and print to PDF")
    subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={PDF}", HTML.as_uri()], check=True, capture_output=True, timeout=120)
    print(f"wrote {PDF.relative_to(ROOT)} ({PDF.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
