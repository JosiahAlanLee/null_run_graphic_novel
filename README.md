# Null Run Graphic Novel

An original graphic-novel adaptation project set in the Null Run universe.

## Chapter One: The Gauge

`manuscript/chapter-01.json` is the first complete reader vertical slice: an original three-scene screenplay introducing Mara, Ilex, the gauge, and the choice that starts the Null Run. It is a text reader edition, not yet an illustrated comic.

The dependency-free builder validates the manuscript and produces:

- a semantic, responsive HTML reading edition;
- a deterministic PDF with selectable text and built-in Helvetica fonts;
- a JSON manifest binding the source, HTML, and PDF with SHA-256 hashes.

## Build

Python 3.9 or newer is sufficient; there are no third-party dependencies.

```sh
python3 tools/build_reader.py manuscript/chapter-01.json --out build/chapter-01
```

This writes `build/chapter-01.html`, `build/chapter-01.pdf`, and `build/chapter-01.manifest.json`. Generated files are intentionally not committed.

Run the tests with:

```sh
python3 -m unittest discover -s tools -p 'test_*.py' -v
```

## Manuscript format

A chapter has exactly `title`, `chapter`, and a non-empty `scenes` list. Each scene has a `heading`, a non-empty `action` list of strings, and a `dialogue` list. Dialogue entries have exactly `character` and `line`. Unknown fields, empty text, and malformed structures fail the build rather than being silently ignored.

The PDF uses a small deterministic layout engine and WinAnsi encoding. Unsupported characters are replaced in the PDF; the HTML remains full Unicode. Pagination is intentionally simple and does not yet provide comic panels, lettering, artwork, or accessible PDF tags.
