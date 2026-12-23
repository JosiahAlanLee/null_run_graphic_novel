#!/usr/bin/env python3
"""Validate a JSON screenplay chapter and build deterministic HTML and PDF readers."""

import argparse
import hashlib
import html
import json
from pathlib import Path
import textwrap

PAGE_W, PAGE_H = 612, 792
MARGIN = 64
LEADING = 15


def _text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty string")
    return value.strip()


def load_script(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) != {"title", "chapter", "scenes"}:
        raise ValueError("script must contain exactly title, chapter, and scenes")
    script = {
        "title": _text(data["title"], "title"),
        "chapter": _text(data["chapter"], "chapter"),
        "scenes": [],
    }
    if not isinstance(data["scenes"], list) or not data["scenes"]:
        raise ValueError("scenes must be a non-empty list")
    for number, scene in enumerate(data["scenes"], 1):
        label = f"scene {number}"
        if not isinstance(scene, dict) or set(scene) != {"heading", "action", "dialogue"}:
            raise ValueError(f"{label} must contain exactly heading, action, and dialogue")
        heading = _text(scene["heading"], f"{label} heading")
        if not isinstance(scene["action"], list) or not scene["action"]:
            raise ValueError(f"{label} action must be a non-empty list")
        action = [_text(line, f"{label} action") for line in scene["action"]]
        if not isinstance(scene["dialogue"], list):
            raise ValueError(f"{label} dialogue must be a list")
        dialogue = []
        for line_number, line in enumerate(scene["dialogue"], 1):
            if not isinstance(line, dict) or set(line) != {"character", "line"}:
                raise ValueError(f"{label} dialogue {line_number} needs character and line")
            dialogue.append({
                "character": _text(line["character"], "character"),
                "line": _text(line["line"], "dialogue line"),
            })
        script["scenes"].append({"heading": heading, "action": action, "dialogue": dialogue})
    return script


def render_html(script):
    scenes = []
    for scene in script["scenes"]:
        action = "".join(f"<p>{html.escape(line)}</p>" for line in scene["action"])
        dialogue = "".join(
            f'<div class="line"><dt>{html.escape(line["character"])}</dt>'
            f'<dd>{html.escape(line["line"])}</dd></div>'
            for line in scene["dialogue"]
        )
        scenes.append(
            f'<section class="scene"><h2>{html.escape(scene["heading"])}</h2>'
            f'<div class="action">{action}</div><dl class="dialogue">{dialogue}</dl></section>'
        )
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(script["title"])} — {html.escape(script["chapter"])}</title>
<style>body{{max-width:44rem;margin:2rem auto;padding:0 1rem;background:#f4f0e6;color:#181818;font:18px/1.55 Georgia,serif}}h1{{letter-spacing:.12em}}h2{{margin-top:2.5rem;font:700 1rem/1.4 system-ui,sans-serif;letter-spacing:.04em}}.action{{margin:1rem 0}}.line{{margin:1rem 0}}dt{{font:700 .85rem system-ui,sans-serif;letter-spacing:.08em}}dd{{margin:.25rem 0 0 2rem}}@media print{{body{{max-width:none;margin:0;background:white}}.scene{{break-inside:avoid}}}}</style>
</head><body><header><h1>{html.escape(script["title"])}</h1><p>{html.escape(script["chapter"])}</p></header>
<main>{''.join(scenes)}</main></body></html>\n'''


def _blocks(script):
    yield script["title"], "F2", 20, 0, 8
    yield script["chapter"], "F2", 14, 0, 20
    for scene in script["scenes"]:
        yield scene["heading"], "F2", 11, 0, 18
        for line in scene["action"]:
            yield line, "F1", 11, 0, 8
        for line in scene["dialogue"]:
            yield line["character"], "F2", 10, 24, 8
            yield line["line"], "F1", 11, 24, 2


def layout_pdf(script):
    """Lay out simple, selectable text pages using only built-in PDF fonts."""
    pages = [[]]
    y = PAGE_H - MARGIN

    def new_page():
        nonlocal y
        pages.append([])
        y = PAGE_H - MARGIN

    for text, font, size, indent, before in _blocks(script):
        y -= before
        width = max(12, int((PAGE_W - 2 * MARGIN - indent) / (size * 0.48)))
        lines = textwrap.wrap(text, width=width, break_long_words=False, break_on_hyphens=False) or [""]
        if y - LEADING * len(lines) < MARGIN:
            new_page()
        for line in lines:
            if y < MARGIN:
                new_page()
            pages[-1].append((line, font, size, MARGIN + indent, y))
            y -= LEADING
        y -= 3
    return pages


def _pdf_string(text):
    raw = text.encode("cp1252", "replace")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def render_pdf(script):
    pages = layout_pdf(script)
    objects = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        4: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    }
    page_refs = []
    next_object = 5
    for commands in pages:
        page_object, content_object = next_object, next_object + 1
        next_object += 2
        page_refs.append(page_object)
        stream = bytearray()
        for text, font, size, x, y in commands:
            stream.extend(b"BT /" + font.encode() + b" " + str(size).encode() +
                          b" Tf 1 0 0 1 " + str(x).encode() + b" " + str(y).encode() +
                          b" Tm (" + _pdf_string(text) + b") Tj ET\n")
        objects[page_object] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_W} {PAGE_H}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_object} 0 R >>"
        ).encode()
        objects[content_object] = (f"<< /Length {len(stream)} >>\nstream\n".encode() +
                                   bytes(stream) + b"endstream")
    kids = " ".join(f"{ref} 0 R" for ref in page_refs)
    objects[2] = f"<< /Type /Pages /Count {len(pages)} /Kids [{kids}] >>".encode()

    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = {0: 0}
    for number in range(1, max(objects) + 1):
        offsets[number] = len(output)
        output.extend(f"{number} 0 obj\n".encode())
        output.extend(objects[number])
        output.extend(b"\nendobj\n")
    xref = len(output)
    count = max(objects) + 1
    output.extend(f"xref\n0 {count}\n".encode())
    output.extend(b"0000000000 65535 f \n")
    for number in range(1, count):
        output.extend(f"{offsets[number]:010d} 00000 n \n".encode())
    output.extend(f"trailer\n<< /Size {count} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(output), len(pages)


def build(script_path, output_prefix):
    script_path = Path(script_path)
    script = load_script(script_path)
    html_data = render_html(script).encode("utf-8")
    pdf_data, page_count = render_pdf(script)
    output_prefix = Path(output_prefix)
    output_prefix.parent.mkdir(parents=True, exist_ok=True)
    html_path = output_prefix.with_suffix(".html")
    pdf_path = output_prefix.with_suffix(".pdf")
    html_path.write_bytes(html_data)
    pdf_path.write_bytes(pdf_data)
    manifest = {
        "format": "null-run-reader-build-v1",
        "source": script_path.name,
        "source_sha256": hashlib.sha256(script_path.read_bytes()).hexdigest(),
        "scenes": len(script["scenes"]),
        "pages": page_count,
        "outputs": {
            html_path.name: hashlib.sha256(html_data).hexdigest(),
            pdf_path.name: hashlib.sha256(pdf_data).hexdigest(),
        },
    }
    manifest_path = output_prefix.with_suffix(".manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("script", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="output prefix, without a suffix")
    args = parser.parse_args(argv)
    try:
        manifest = build(args.script, args.out)
        print(json.dumps(manifest, sort_keys=True))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.exit(2, f"error: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
