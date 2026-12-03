import io
import sys
import tempfile
import unittest
from pathlib import Path

from loj_spec_site import build


class Utf8StdoutTest(unittest.TestCase):
    def test_japanese_progress_line_on_a_legacy_code_page(self):
        saved = sys.stdout
        raw = io.BytesIO()
        legacy = io.TextIOWrapper(raw, encoding="cp1252")
        sys.stdout = legacy
        try:
            with self.assertRaises(UnicodeEncodeError):  # what happened on the Windows runners
                print("組1", flush=True)
            build.utf8_stdout()
            print("組1: 30 docs", flush=True)
            written = raw.getvalue()
        finally:
            sys.stdout = saved
            legacy.detach()  # leave the buffer to the test; closing the wrapper would close it
        self.assertIn("組1: 30 docs".encode("utf-8"), written)


class LandingTest(unittest.TestCase):
    def test_landing_page_embeds_tokens_and_footer(self):
        built = [{"slug": "kumi1", "name": "組1", "tag": "loj/v1alpha2", "commit": "abc1234",
                  "date": "2026-12-03", "requirements": 1, "pdf": True}]
        with tempfile.TemporaryDirectory() as d:
            build.write_landing(Path(d), built, "https://example.invalid/loj-spec")
            page = (Path(d) / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("{{", page)
        self.assertIn("--color-primitive-blue-900:", page)  # the DADS tokens
        self.assertIn("--ink:", page)                         # site.css
        self.assertIn('class="site-foot"', page)
        self.assertIn('href="kumi1/"', page)


class TemplateTest(unittest.TestCase):
    def test_every_placeholder_of_the_page_template_is_filled(self):
        # build_combination fills the template from this set of keys; keep them in step
        import re
        template = (build.ASSETS / "template.html").read_text(encoding="utf-8")
        source = Path(build.__file__).read_text(encoding="utf-8")
        for key in sorted(set(re.findall(r"\{\{[A-Z]+\}\}", template))):
            with self.subTest(key=key):
                self.assertIn(f'"{key}":', source)


if __name__ == "__main__":
    unittest.main()
