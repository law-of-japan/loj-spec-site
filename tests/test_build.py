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
        self.assertIn('<button id="theme-toggle"', page)
        self.assertIn('class="page-controls"', page)
        self.assertIn('"loj-theme"', page)
        self.assertIn('aria-label="テーマ：', page)
        self.assertNotIn('theme-text', page)  # the button shows the icon only
        self.assertNotIn('aria-pressed=', page)

    def test_theme_button_is_a_dads_outline_button(self):
        # DADS button (ボタン), outline, sm; the same button on the landing page and on each 組's page
        want = '<button id="theme-toggle" class="theme button" data-type="outline" data-size="sm" type="button"'
        for name in ("landing.html", "template.html"):
            text = (build.ASSETS / name).read_text(encoding="utf-8")
            with self.subTest(page=name):
                self.assertEqual(text.count(want), 1)
                self.assertNotIn("ghost", text)
        css = (build.ASSETS / "site.css").read_text(encoding="utf-8")
        for rule in ('.button[data-type="outline"] {', '.button[data-size="sm"] {', '.button[data-size="sm"]::after {'):
            with self.subTest(rule=rule):
                self.assertIn(rule, css)

    def test_landing_item_is_a_resource_list_item(self):
        item = build.landing_item({"slug": "kumi1", "name": "組1", "tag": "loj/v1alpha2", "commit": "abc1234",
                                   "date": "2026-12-03", "requirements": 153, "pdf": True})
        self.assertIn('<h2 class="resource-title"><a href="kumi1/">組1</a></h2>', item)
        self.assertIn('<a href="kumi1/loj-kumi1.pdf" aria-label="組1のPDF">PDF</a>', item)
        self.assertIn("要件 153件", item)
        without_pdf = build.landing_item({"slug": "kumi1", "name": "組1", "tag": "t", "commit": "c",
                                          "date": "d", "requirements": 0})
        self.assertNotIn(".pdf", without_pdf)

    def test_landing_item_escapes_config_values(self):
        item = build.landing_item({"slug": "a&b", "name": "<組>", "tag": "x\"y", "commit": "c",
                                   "date": "d", "requirements": 1, "pdf": True})
        self.assertNotIn("<組>", item)
        self.assertIn("&lt;組&gt;", item)
        self.assertIn('href="a&amp;b/"', item)
        self.assertIn("x&quot;y", item)


class VersionStatesTest(unittest.TestCase):
    README = ("| ディレクトリ | 対象 | schemaVersion | 状態 |\n|---|---|---|---|\n"
              "| [common/v1alpha2](common/v1alpha2/01-overview.md) | 草案でない版 | なし（共通の型の版） | 公開 |\n"
              "| [v1alpha4](v1alpha4/01-overview.md) | 印を加えた版 | `loj/v1alpha4` | 草案 |\n"
              "| [v1alpha1](v1alpha1/01-overview.md)（`loj/v1alpha1`） | 凍結。内容を変えない | `loj/v1alpha2` |\n")
    STATES = {"spec/common/v1alpha2": "公開", "spec/v1alpha4": "草案", "spec/v1alpha1": "凍結"}

    def config(self, ref="{draft}", new="spec/v1alpha4", title="（草案）", part="spec/common/v1alpha2",
               draft_part="spec/v1alpha4"):
        return {"combinations": [{
            "name": "組9", "parts": [{"dir": part}], "draftParts": [{"dir": draft_part}],
            "diffs": [{"key": "d", "title": title, "note": "", "badge": {},
                       "old": {"ref": "{tag}", "dir": "spec/v1alpha1", "label": ""},
                       "new": {"ref": ref, "dir": new, "label": ""}}]}]}

    def test_states_are_read_from_the_readme_tables(self):
        self.assertEqual(build.version_states(self.README), self.STATES)

    def test_matching_config_passes(self):
        build.check_states(self.config(), self.STATES)
        build.check_states(self.config(ref="x", new="spec/common/v1alpha2", title=""), self.STATES)

    def test_mismatches_stop_the_build(self):
        for name, cfg in {
            "published version still read from main": self.config(new="spec/common/v1alpha2", title=""),
            "published version still called a draft": self.config(ref="x", new="spec/common/v1alpha2"),
            "draft read from a tag": self.config(ref="x"),
            "draft not called a draft": self.config(title=""),
            "draft as a chapter": self.config(part="spec/v1alpha4"),
            "published version as a draft part": self.config(draft_part="spec/common/v1alpha2"),
            "unknown version": self.config(part="spec/v9"),
        }.items():
            with self.subTest(name), self.assertRaises(SystemExit):
                build.check_states(cfg, self.STATES)


class FakeSpec:
    """A checkout with one 組 of one kind, whose version has no conformance suite."""
    files = {
        "spec/README.md": "# 入口\n\n本文\n",
        "docs/glossary.md": "# 用語集\n\n本文\n",
        "spec/common/v1alpha2/01-overview.md": "# 共通\n\n前書き\n\n## CORE-01 構成\n\n本文\n",
    }

    def git(self, *args):
        return "abc1234\n"

    def show(self, ref, path):
        return self.files[path]

    def ls_md(self, ref, d):
        return sorted(p for p in self.files if p.startswith(d + "/"))


class CombinationTest(unittest.TestCase):
    def build(self, **part):
        combo = {"slug": "kumi9", "name": "組9", "tag": "t",
                 "parts": [{"key": "common", "dir": "spec/common/v1alpha2", "label": "共通の要件", **part}],
                 "draftParts": [{"dir": "spec/loj-rebuild/v1alpha2", "label": "再構築"}]}
        with tempfile.TemporaryDirectory() as d:
            info = build.build_combination(FakeSpec(), {"repoUrl": "https://example.invalid/s"}, combo, Path(d), "main")
            return info, (Path(d) / "index.html").read_text(encoding="utf-8")

    def test_version_without_a_suite(self):
        info, page = self.build()
        self.assertEqual(info["requirements"], 1)
        self.assertIn('id="CORE-01"', page)
        self.assertNotIn('<details class="cases">', page)

    def test_named_suite_must_exist(self):
        with self.assertRaises(KeyError):
            self.build(conformance="conformance/common/v1alpha2")

    def test_draft_part_is_linked_not_included(self):
        _, page = self.build()
        self.assertIn("草案の章は載せていない", page)
        self.assertEqual(page.count('href="https://example.invalid/s/tree/main/spec/loj-rebuild/v1alpha2"'), 2)


class GlossaryRowIdsTest(unittest.TestCase):
    def test_only_named_rows_get_an_id(self):
        inner = "<tr>\n<td>既知</td>\n</tr>\n<tr>\n<td>不明</td>\n</tr>"
        out = build.glossary_row_ids(inner, {"既知": "gloss-both"})
        self.assertIn('<tr id="gloss-both">\n<td>既知</td>', out)
        self.assertIn("<tr>\n<td>不明</td>", out)
        self.assertNotIn('id=""', out)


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
