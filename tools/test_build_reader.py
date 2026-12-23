import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

MODULE_PATH = Path(__file__).with_name("build_reader.py")
SPEC = importlib.util.spec_from_file_location("build_reader", MODULE_PATH)
reader = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(reader)
ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "manuscript" / "chapter-01.json"


class ReaderBuildTests(unittest.TestCase):
    def test_chapter_build_is_deterministic_and_manifest_binds_outputs(self):
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "first" / "chapter"
            second = Path(directory) / "second" / "chapter"
            manifest = reader.build(SCRIPT, first)
            reader.build(SCRIPT, second)
            for suffix in (".html", ".pdf"):
                self.assertEqual(first.with_suffix(suffix).read_bytes(),
                                 second.with_suffix(suffix).read_bytes())
            pdf = first.with_suffix(".pdf").read_bytes()
            html_data = first.with_suffix(".html").read_bytes()
            self.assertTrue(pdf.startswith(b"%PDF-1.4"))
            self.assertTrue(pdf.endswith(b"%%EOF\n"))
            self.assertIn(b"/Type /Page", pdf)
            self.assertEqual(manifest["scenes"], 3)
            self.assertGreaterEqual(manifest["pages"], 1)
            self.assertEqual(manifest["source_sha256"], hashlib.sha256(SCRIPT.read_bytes()).hexdigest())
            saved = json.loads(first.with_suffix(".manifest.json").read_text())
            self.assertEqual(saved, manifest)
            for name, digest in manifest["outputs"].items():
                data = (first.parent / name).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), digest)
            self.assertEqual(manifest["outputs"]["chapter.html"], hashlib.sha256(html_data).hexdigest())

    def test_pdf_xref_offsets_point_to_their_objects(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "chapter"
            manifest = reader.build(SCRIPT, output)
            pdf = output.with_suffix(".pdf").read_bytes()
            xref = int(pdf.rsplit(b"startxref\n", 1)[1].splitlines()[0])
            self.assertEqual(pdf[xref:xref + 4], b"xref")
            lines = pdf[xref:].splitlines()
            count = int(lines[1].split()[1])
            rows = lines[3:2 + count]
            for number, row in enumerate(rows, 1):
                if not row or row.endswith(b" f "):
                    continue
                offset = int(row[:10])
                self.assertTrue(pdf[offset:].startswith(f"{number} 0 obj".encode()), number)
            self.assertEqual(manifest["pages"], pdf.count(b"/Type /Page "))

    def test_html_escapes_manuscript_text(self):
        script = reader.load_script(SCRIPT)
        script["title"] = 'Null <Run> & "Friends"'
        script["scenes"][0]["action"][0] = "A <gauge> & a \"reading\"."
        rendered = reader.render_html(script)
        self.assertIn("Null &lt;Run&gt; &amp; &quot;Friends&quot;", rendered)
        self.assertIn("A &lt;gauge&gt; &amp; a &quot;reading&quot;.", rendered)
        self.assertNotIn("A <gauge>", rendered)

    def test_malformed_scripts_are_rejected(self):
        valid = json.loads(SCRIPT.read_text())
        cases = []
        missing = dict(valid)
        del missing["title"]
        cases.append(missing)
        empty = dict(valid, scenes=[])
        cases.append(empty)
        bad_scene = dict(valid)
        bad_scene["scenes"] = [dict(valid["scenes"][0], action=[])]
        cases.append(bad_scene)
        bad_line = dict(valid)
        bad_line["scenes"] = [dict(valid["scenes"][0], dialogue=[{"character": "MARA"}])]
        cases.append(bad_line)
        extra = dict(valid, unexpected=True)
        cases.append(extra)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            for case in cases:
                with self.subTest(case=case):
                    path.write_text(json.dumps(case))
                    with self.assertRaises(ValueError):
                        reader.load_script(path)


if __name__ == "__main__":
    unittest.main()
