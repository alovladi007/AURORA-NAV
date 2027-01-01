"""Standard-library checks for the offline writer. No template or archive downloads."""

import base64
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from app.reanalysis import desk

JSON_SLOT = '<script id="local" type="application/json">\n__AURORA_DATA__\n</script>'
MAP_SLOT = '<img alt="relief" src="__AURORA_MAP__">'
# Small in-memory substitute for the validated regional PNG.
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


class DeskTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.template = root / "desk.html"
        self.output = root / "bundle" / "research.html"
        self.template.write_text(JSON_SLOT + MAP_SLOT, encoding="utf-8")
        self.enterContext(patch.object(desk, "TEMPLATE", self.template))
        self.payload = self.enterContext(patch.object(desk, "_payload", return_value={"n": 1}))
        self.relief = self.enterContext(patch.object(desk, "_relief_png", return_value=PNG))

    def test_safe_compact_unicode_json_and_embedded_png_in_either_order(self):
        value = {
            "label": "Île-à-Vache · 25 °C",
            "text": '</ScRiPt><script>alert("x")</script><!--&\u2028\u2029',
            "literal": "__AURORA_MAP__ __AURORA_DATA__",
            "data": [None, 0, -1.25],
        }
        self.payload.return_value = value
        for i, slots in enumerate((JSON_SLOT + MAP_SLOT, MAP_SLOT + JSON_SLOT)):
            self.template.write_text("<!doctype html>" + slots, encoding="utf-8")
            output = self.output.with_name(f"view-{i}.html")
            desk.export(output)
            html = output.read_text(encoding="utf-8")
            self.assertEqual(html.lower().count("</script>"), 1)
            encoded = html.split('type="application/json">')[1].split("</script>")[0].strip()
            self.assertEqual(json.loads(encoded), value)
            self.assertIn('"label":"Île-à-Vache · 25 °C"', encoded)
            self.assertNotRegex(encoded, "[<>&\u2028\u2029]")
            uri = html.split('src="data:image/png;base64,')[1].split('"')[0]
            self.assertEqual(base64.b64decode(uri, validate=True), PNG)

    def test_reject_missing_duplicated_or_executable_placeholders_before_reading_data(self):
        for template in (
            MAP_SLOT,
            JSON_SLOT,
            JSON_SLOT * 2 + MAP_SLOT,
            JSON_SLOT + MAP_SLOT * 2,
            "<script>__AURORA_DATA__</script>" + MAP_SLOT,
            '<script type="application/json"></script>__AURORA_DATA__' + MAP_SLOT,
            '<script type="application/json" src="file">__AURORA_DATA__</script>' + MAP_SLOT,
            "<!--" + JSON_SLOT + "-->" + MAP_SLOT,
            JSON_SLOT.replace("__AURORA_DATA__", '"__AURORA_DATA__"') + MAP_SLOT,
        ):
            with self.subTest(template=template):
                self.template.write_text(template, encoding="utf-8")
                with self.assertRaises(ValueError):
                    desk.export(self.output)
        self.payload.assert_not_called()
        self.relief.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_invalid_numbers_leave_no_partial_output(self):
        for number in (float("nan"), float("inf"), -float("inf")):
            with self.subTest(number=number):
                self.payload.return_value = {"samples": [number]}
                with self.assertRaises(ValueError):
                    desk.export(self.output)
                self.assertEqual(list(self.output.parent.iterdir()), [])

    def test_existing_file_or_dangling_symlink_is_never_replaced(self):
        self.output.parent.mkdir()
        self.output.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            desk.export(self.output)
        self.assertEqual(self.output.read_bytes(), b"keep")
        link = self.output.with_name("link.html")
        link.symlink_to("missing.html")
        with self.assertRaises(FileExistsError):
            desk.export(link)
        self.assertTrue(link.is_symlink())
        self.payload.assert_not_called()
        self.relief.assert_not_called()

    def test_concurrent_creation_wins_without_leaving_a_staged_file(self):
        def competing_writer():
            self.output.write_bytes(b"other writer")
            return {"n": 1}

        self.payload.side_effect = competing_writer
        with self.assertRaises(FileExistsError):
            desk.export(self.output)
        self.assertEqual(self.output.read_bytes(), b"other writer")
        self.assertEqual(list(self.output.parent.iterdir()), [self.output])

    def test_cli_reports_failure_cleans_up_then_succeeds(self):
        self.relief.side_effect = ValueError("invalid local image")
        stderr = io.StringIO()
        with redirect_stderr(stderr), self.assertRaises(SystemExit) as failed:
            desk.main(["--output", str(self.output)])
        self.assertEqual(failed.exception.code, 2)
        self.assertIn("invalid local image", stderr.getvalue())
        self.assertEqual(list(self.output.parent.iterdir()), [])
        self.relief.side_effect = None
        with redirect_stdout(io.StringIO()):
            desk.main(["--output", str(self.output)])
        self.assertIn('{"n":1}', self.output.read_text(encoding="utf-8"))
        self.assertEqual(list(self.output.parent.iterdir()), [self.output])

    def test_cli_requires_output_and_template(self):
        self.template.unlink()
        for args in ([], ["--output", str(self.output)]):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as failed:
                desk.main(args)
            self.assertEqual(failed.exception.code, 2)
        self.payload.assert_not_called()
        self.relief.assert_not_called()
        self.assertFalse(self.output.exists())
