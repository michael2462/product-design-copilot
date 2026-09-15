"""python -m scripts.export_specification_pdf

Renders docs/system_specification.md to docs/system_specification.pdf via headless
Chrome/Edge print-to-PDF. Documentation tooling only: the `markdown` package and a
Chromium browser are NOT runtime dependencies of the application and are deliberately
absent from requirements.txt.
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from scripts.test_retrieval import PROJECT_ROOT

SOURCE = PROJECT_ROOT / "docs" / "system_specification.md"
OUTPUT = PROJECT_ROOT / "docs" / "system_specification.pdf"

BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]

CSS = """
@page { size: A4; margin: 18mm 16mm; }
body { font-family: "Segoe UI", Arial, sans-serif; font-size: 10.5pt; line-height: 1.5;
       color: #1a1a1a; }
h1 { font-size: 20pt; border-bottom: 2px solid #4338ca; padding-bottom: 6px; color: #312e81; }
h2 { font-size: 14pt; margin-top: 22px; color: #3730a3; border-bottom: 1px solid #c7d2fe;
     padding-bottom: 3px; page-break-after: avoid; }
h3 { font-size: 11.5pt; margin-top: 16px; color: #4338ca; page-break-after: avoid; }
table { border-collapse: collapse; width: 100%; margin: 10px 0; font-size: 9pt;
        page-break-inside: avoid; }
th { background: #eef2ff; text-align: left; }
th, td { border: 1px solid #c7d2fe; padding: 5px 7px; vertical-align: top; }
code { background: #f1f5f9; padding: 1px 4px; border-radius: 3px;
       font-family: Consolas, monospace; font-size: 9pt; }
pre { background: #f8fafc; border: 1px solid #cbd5e1; border-left: 3px solid #4338ca;
      padding: 9px; overflow-x: auto; page-break-inside: avoid; }
pre code { background: none; font-size: 8.5pt; }
hr { border: none; border-top: 1px solid #e2e8f0; margin: 18px 0; }
li { margin: 3px 0; }
"""


def find_browser():
    for path in BROWSERS:
        if Path(path).is_file():
            return path
    return shutil.which("chrome") or shutil.which("msedge")


def main():
    try:
        import markdown
    except ImportError:
        print("Install the doc tool first:  pip install markdown", file=sys.stderr)
        return 1
    browser = find_browser()
    if not browser:
        print("No Chrome/Edge found; cannot print to PDF.", file=sys.stderr)
        return 1

    body = markdown.markdown(SOURCE.read_text(encoding="utf-8"),
                             extensions=["tables", "fenced_code", "toc", "sane_lists"])
    html = (f"<!doctype html><html><head><meta charset='utf-8'>"
            f"<title>Product Design Copilot - System Specification</title>"
            f"<style>{CSS}</style></head><body>{body}</body></html>")

    with tempfile.TemporaryDirectory() as tmp:
        source_html = Path(tmp) / "spec.html"
        source_html.write_text(html, encoding="utf-8")
        result = subprocess.run(
            [browser, "--headless", "--disable-gpu", "--no-sandbox",
             "--no-pdf-header-footer", f"--print-to-pdf={OUTPUT}",
             source_html.as_uri()],
            capture_output=True, text=True, timeout=180,
            # The console codepage here is not UTF-8; never let browser chatter
            # crash the reader thread on an undecodable byte.
            encoding="utf-8", errors="replace",
        )
    if not OUTPUT.is_file() or OUTPUT.stat().st_size == 0:
        print(f"PDF not produced (exit {result.returncode}). {result.stderr[-300:]}", file=sys.stderr)
        return 1
    print(f"Wrote {OUTPUT} ({OUTPUT.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
