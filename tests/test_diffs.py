import unittest

from loj_spec_site import diffs
from loj_spec_site.build import slugify


def sections(text, path="spec/x/01.md"):
    return diffs.split_sections([(path, text)])


class SplitSections(unittest.TestCase):
    def test_requirement_heading_with_and_without_name(self):
        named = sections("# t\n\n## BASIC-01 入力\n\n- a\n")
        bare = sections("# t\n\n## BASIC-01\n\n- a\n")
        self.assertEqual(named[1]["key"], "BASIC-01")
        self.assertEqual(named[1]["title"], "入力")
        self.assertEqual(bare[1]["key"], "BASIC-01")
        self.assertEqual(bare[1]["title"], "")

    def test_heading_inside_code_fence_is_not_a_section(self):
        s = sections("# t\n\n## A-01 x\n\n```markdown\n## B-01 not a heading\n```\n")
        self.assertEqual([x["key"] for x in s], ["lead:t", "A-01"])

    def test_chapter_lead_key_ignores_version(self):
        a = sections("# loj/v1alpha2 — 版パッケージ\n\nlead\n")
        b = sections("# loj/v1alpha3 — 版パッケージ\n\nlead\n")
        self.assertEqual(a[0]["key"], b[0]["key"])

    def test_link_targets_are_ignored(self):
        a = sections("# t\n\n## A-01 x\n\n- see [VAL-04](../a.md)\n")
        b = sections("# t\n\n## A-01 x\n\n- see [VAL-04](../b.md#val-04)\n")
        self.assertEqual(a[1]["norm"], b[1]["norm"])


class Compare(unittest.TestCase):
    def statuses(self, old, new):
        return [(s, (n or o)["key"]) for s, o, n in diffs.compare(sections(old), sections(new))]

    def test_added_changed_removed_renamed(self):
        old = "# t\n\n## A-01 a\n\none\n\n## A-02 b\n\ntwo\n\n## A-03 c\n\nthree\n"
        new = "# t\n\n## A-01 a\n\none!\n\n## A-03 c2\n\nthree\n\n## A-04 d\n\nfour\n"
        self.assertEqual(self.statuses(old, new), [
            ("same", "lead:t"), ("changed", "A-01"), ("removed", "A-02"),
            ("renamed", "A-03"), ("added", "A-04")])

    def test_missing_old_name_is_not_a_rename(self):
        self.assertEqual(self.statuses("# t\n\n## A-01\n\nx\n", "# t\n\n## A-01 名前\n\nx\n"),
                         [("same", "lead:t"), ("same", "A-01")])

    def test_inline_diff_marks_only_the_changed_characters(self):
        self.assertEqual(diffs.inline_diff("v1alpha1", "v1alpha2"), "v1alpha<del>1</del><ins>2</ins>")


class Slugify(unittest.TestCase):
    def test_github_style(self):
        self.assertEqual(slugify("SRC-01 ソースの位置"), "src-01-ソースの位置")
        self.assertEqual(slugify("MAN-01 law.yamlの形"), "man-01-lawyamlの形")


if __name__ == "__main__":
    unittest.main()
