# Copyright (c) 2026, ifrs18 contributors
# License: GNU General Public License v3. See license.txt

"""Builds the PDF documents from the Markdown files.

    uv run --no-project --with markdown --with pypdf python docs/build_pdf.py <path to Chrome or Chromium> [browser options]

Fonts: Liberation Sans or Arial, and Noto Sans Arabic for the Arabic guide.
"""

import base64
import html
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown
from pypdf import PdfReader, PdfWriter

DOCS = Path(__file__).resolve().parent
APP = DOCS.parent / "ifrs18"
VERSION = re.search(r'__version__ = "(.+?)"', (APP / "__init__.py").read_text(encoding="utf-8")).group(1)
CHAPTERS = (
	"setup-guide",
	"user-guide",
	"transition-guide",
	"requirement-matrix",
	"technical-reference",
	"testing",
	"support",
	"privacy",
	"terms",
)
DOCUMENTS = (
	{
		"file": "ifrs18-manual-en.pdf",
		"lang": "en",
		"dir": "ltr",
		"title": "IFRS 18 for ERPNext",
		"subtitle": "Complete manual",
		"version": f"Version {VERSION} · ERPNext 15 and 16",
		"contents": "Contents",
		"chapters": CHAPTERS,
		"note": "An independent open-source project. Not affiliated with or endorsed by the IFRS Foundation. "
		"Use the official text of the standard for accounting decisions.",
	},
	{
		"file": "ifrs18-user-guide-ar.pdf",
		"lang": "ar",
		"dir": "rtl",
		"title": "المعيار 18 في ERPNext",
		"subtitle": "دليل المستخدم",
		"version": f"الإصدار {VERSION} · ERPNext 15 و 16",
		"contents": "المحتويات",
		"chapters": ("user-guide.ar",),
		"note": "مشروع مستقل مفتوح المصدر، غير تابع لمؤسسة المعايير الدولية للتقرير المالي ولا معتمد منها. "
		"ارجع إلى النص الرسمي للمعيار عند اتخاذ القرارات المحاسبية.",
	},
)
CSS = """
@page { size: A4; margin: 20mm 18mm 18mm;
  @bottom-center { content: counter(page); font: 8.5pt "Liberation Sans", Arial, sans-serif; color: #5b6b73; } }
@page :first { margin: 0; @bottom-center { content: none; } }
* { box-sizing: border-box; }
body { margin: 0; color: #1c2b33; font: 10pt/1.5 "Liberation Sans", Arial, "Noto Sans Arabic", sans-serif; }
[lang=ar] body { font-family: "Noto Sans Arabic", "Liberation Sans", Arial, sans-serif; line-height: 1.8; }
.cover { height: 296mm; padding: 62mm 24mm 24mm; background: #0c3a4a; color: #fff; display: flex;
  flex-direction: column; break-after: page; print-color-adjust: exact; }
.cover img { width: 30mm; } .cover h1 { font-size: 32pt; line-height: 1.25; margin: 12mm 0 2mm; color: #fff; border: 0; }
.cover .sub { font-size: 17pt; color: #f3b84c; } .cover .ver { margin-top: 5mm; color: #c0e6e2; }
.cover .note { margin-top: auto; font-size: 9pt; color: #c0e6e2; }
.toc { break-after: page; } .toc a { display: flex; gap: 3mm; color: inherit; padding: .8mm 0; }
.toc a::before { content: ""; order: 1; flex: 1; border-bottom: 1px dotted #9fb0b8; margin-bottom: 1.6mm; }
.toc b, .toc i { font-style: normal; font-weight: inherit; } .toc i { order: 2; }
.toc .l1 { font-weight: bold; margin-top: 2.5mm; } .toc .l2 { padding-inline-start: 6mm; font-weight: normal; }
.chapter + .chapter { break-before: page; }
h1, h2, h3, h4 { color: #0c3a4a; line-height: 1.35; break-after: avoid; }
h1 { font-size: 21pt; margin: 0 0 5mm; padding-bottom: 2.5mm; border-bottom: 1.2mm solid #f3b84c; }
h2 { font-size: 14pt; margin: 8mm 0 2.5mm; } h3 { font-size: 11.5pt; margin: 6mm 0 2mm; }
p, ul, ol { margin: 0 0 3mm; } ul, ol { padding-inline-start: 6mm; } li { margin-bottom: 1mm; }
a { color: #0b6b7d; text-decoration: none; }
table { width: 100%; border-collapse: collapse; margin: 2mm 0 5mm; font-size: 9pt; }
thead { display: table-header-group; } tr { break-inside: avoid; }
th, td { border: 1px solid #cfd9dd; padding: 1.7mm 2.2mm; text-align: start; vertical-align: top; }
th { background: #e6f1f2; color: #0c3a4a; print-color-adjust: exact; }
code { font: 8.8pt "Liberation Mono", "DejaVu Sans Mono", monospace; background: #f0f4f5; padding: 0 1mm;
  overflow-wrap: anywhere; print-color-adjust: exact; }
pre { background: #f0f4f5; padding: 3mm; break-inside: avoid; white-space: pre-wrap; direction: ltr; }
pre code { padding: 0; } td:first-child code { overflow-wrap: normal; } blockquote { margin: 0 0 4mm; padding: 2mm 4mm; border-inline-start: 1mm solid #f3b84c; }
"""


def build_chapter(name, chapters):
	"""Return the chapter's HTML and its headings as (level, anchor, text)."""
	text = (DOCS / f"{name}.md").read_text(encoding="utf-8")
	text = re.sub(r"^</?div.*$", "", text, flags=re.M)
	body = markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists"])
	headings = []

	def add_anchor(match):
		level, content = int(match[1]), match[2]
		anchor = f"{name.replace('.', '-')}-{len(headings)}"
		headings.append((level, anchor, re.sub(r"<[^>]+>", "", content)))
		return f'<h{level} id="{anchor}">{content}</h{level}>'

	body = re.sub(r"<h([1-4])>(.*?)</h\1>", add_anchor, body)

	def resolve(match):
		target = match[1].removesuffix(".md")
		if target in chapters:
			return f'<a href="#{target.replace(".", "-")}-0">{match[2]}</a>'
		return match[0] if match[1].startswith("http") else match[2]

	body = re.sub(r'<a href="([^"#]+)">(.*?)</a>', resolve, body)
	return f'<section class="chapter">{body}</section>', headings


def build_html(document, pages):
	parts = [build_chapter(name, document["chapters"]) for name in document["chapters"]]
	toc = "".join(
		f'<a class="l{level}" href="#{anchor}"><b>{text}</b><i>{pages.get(anchor, "")}</i></a>'
		for _body, headings in parts
		for level, anchor, text in headings
		if level <= 2
	)
	logo = base64.b64encode((APP / "public" / "images" / "ifrs18-logo.png").read_bytes()).decode()
	text = {k: html.escape(v) for k, v in document.items() if isinstance(v, str)}
	return f"""<!doctype html><html lang="{text["lang"]}" dir="{text["dir"]}"><head><meta charset="utf-8">
<title>{text["title"]} - {text["subtitle"]}</title><style>{CSS}</style></head><body>
<div class="cover"><img src="data:image/png;base64,{logo}" alt=""><h1>{text["title"]}</h1>
<div class="sub">{text["subtitle"]}</div><div class="ver">{text["version"]}</div><div class="note">{text["note"]}</div></div>
<nav class="toc"><h1>{text["contents"]}</h1>{toc}</nav>{"".join(body for body, _headings in parts)}</body></html>"""


def render(command, source, target):
	subprocess.run(
		[
			*command,
			"--headless",
			"--disable-gpu",
			"--no-pdf-header-footer",
			"--generate-pdf-document-outline",
			f"--print-to-pdf={target}",
			source.as_uri(),
		],
		check=True,
		capture_output=True,
		timeout=120,
	)


def main(command):
	(DOCS / "pdf").mkdir(exist_ok=True)
	with tempfile.TemporaryDirectory() as folder:
		source, draft = Path(folder, "source.html"), Path(folder, "draft.pdf")
		for document in DOCUMENTS:
			pages = {}
			# the first pass finds the page of each heading, the second prints those numbers
			for _pass in range(2):
				source.write_text(build_html(document, pages), encoding="utf-8")
				render(command, source, draft)
				reader = PdfReader(draft)
				pages = {
					name.lstrip("/"): reader.get_destination_page_number(destination) + 1
					for name, destination in reader.named_destinations.items()
				}
			writer = PdfWriter(clone_from=draft)
			writer.add_metadata({"/Title": f"{document['title']} - {document['subtitle']}"})
			writer.compress_identical_objects()
			target = DOCS / "pdf" / document["file"]
			writer.write(target)
			print(target.name, len(reader.pages), "pages,", target.stat().st_size // 1024, "KB")


if __name__ == "__main__":
	main(sys.argv[1:])
