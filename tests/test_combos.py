import unittest

from loj_spec_site import combos

README = """# 入口

## 組み合わせて使える版

前書き

| 組 | `loj` | `loj-history` | `loj-glyphs` | 共通の型 | `loj-collation` |
|---|---|---|---|---|---|
| 1 | v1alpha2 | v1alpha1 | v1alpha1 | v1alpha1 | なし |
| 5 | v1alpha3 | v1alpha1 | v1alpha2 | v1alpha2 | なし |
| 13（草案） | v1alpha4 | v1alpha2 | v1alpha3 | v1alpha2 | v1alpha1 |

### 再構築報告の版

| 組 | 再構築報告の版 |
|---|---|
| 1・4 | `loj-rebuild/v1alpha1` |
| そのほかのすべての組 | `loj-rebuild/v1alpha2`（草案） |

### 登録台帳の版

| 共通の型 | 読める登録台帳の版 |
|---|---|
| v1alpha1 | `loj-registry/v1alpha1` |
| v1alpha2（草案） | `loj-registry/v1alpha1`、`loj-registry/v1alpha3`（草案） |
"""
STATES = {"spec/loj-rebuild/v1alpha1": "公開", "spec/loj-rebuild/v1alpha2": "草案"}


class ReadTest(unittest.TestCase):
    def test_rows(self):
        got = combos.read(README)
        self.assertEqual(list(got), [1, 5, 13])
        self.assertEqual(got[1]["versions"], {"loj": "v1alpha2", "loj-history": "v1alpha1", "loj-glyphs": "v1alpha1",
                                              "common": "v1alpha1", "loj-rebuild": "v1alpha1"})
        self.assertEqual(got[5]["versions"]["loj-rebuild"], "v1alpha2")
        self.assertEqual(got[13]["versions"]["loj-collation"], "v1alpha1")
        self.assertEqual([c["draft"] for c in got.values()], [False, False, True])
        self.assertEqual(got[5]["registries"], ["v1alpha1", "v1alpha3"])

    def test_unreadable_tables_fail(self):
        for name, (old, new) in {
            "no section": ("## 組み合わせて使える版", "## 別の節"),
            "no table": ("| 共通の型 | 読める登録台帳の版 |\n|---|---|\n", ""),
            "unknown column": ("`loj-collation` |", "`loj-new` |"),
            "unknown version cell": ("| 1 | v1alpha2 |", "| 1 | 未定 |"),
            "unknown number cell": ("| 5 |", "| 五 |"),
            "a number twice": ("| 5 |", "| 1 |"),
            "row with a missing cell": ("| 1 | v1alpha2 |", "| 1 |"),
            "a rebuild row twice": ("| そのほかのすべての組 |", "| 4・5 |"),
            "a registry row twice": ("| v1alpha2（草案） |", "| v1alpha1 |"),
            "no rebuild row": ("| そのほかのすべての組 |", "| 5 |"),
            "no registry row": ("| v1alpha1 | `loj-registry/v1alpha1` |\n", ""),
        }.items():
            self.assertEqual(README.count(old), 1, name)
            with self.subTest(name), self.assertRaises(combos.TableError):
                combos.read(README.replace(old, new))


class ResolveTest(unittest.TestCase):
    def resolve(self, number=5, registry="v1alpha1"):
        entry = {"number": number, "slug": "k", "tag": "t", "registry": registry}
        return combos.resolve(entry, combos.read(README), STATES, ["common/v1alpha2"])

    def test_parts_come_from_the_tables(self):
        got = self.resolve()
        self.assertEqual(got["name"], "組5")
        self.assertEqual([p["dir"] for p in got["parts"]],
                         ["spec/common/v1alpha2", "spec/v1alpha3", "spec/loj-history/v1alpha1",
                          "spec/loj-glyphs/v1alpha2", "spec/loj-registry/v1alpha1"])
        self.assertNotIn("conformance", got["parts"][0])
        self.assertEqual(got["parts"][1]["conformance"], "conformance/v1alpha3")
        self.assertEqual(got["parts"][3]["conformance"], "conformance/loj-glyphs/v1alpha2")

    def test_rebuild_is_a_chapter_only_when_published(self):
        self.assertEqual([p["dir"] for p in self.resolve()["draftParts"]], ["spec/loj-rebuild/v1alpha2"])
        one = self.resolve(1)
        self.assertEqual(one["draftParts"], [])
        self.assertEqual(one["parts"][-1]["dir"], "spec/loj-rebuild/v1alpha1")

    def test_unknown_number_or_registry_fails(self):
        for kw in ({"number": 2}, {"registry": "v1alpha2"}):
            with self.subTest(**kw), self.assertRaises(combos.TableError):
                self.resolve(**kw)


class CheckTagTest(unittest.TestCase):
    class Spec:
        def __init__(self, dirs, manifests):
            self.dirs, self.manifests = dirs, manifests

        def ls_md(self, ref, d):
            return [f"{d}/01.md"] if d in self.dirs else []

        def has_path(self, ref, path):
            return path in self.manifests

    def check(self, dirs=("spec/v1",), manifests=(), **part):
        combo = {"name": "組9", "tag": "t", "parts": [{"dir": "spec/v1", **part}]}
        combos.check_tag(combo, self.Spec(dirs, manifests))

    def test_contents_of_the_tag(self):
        suite = {"conformance": "conformance/v1"}
        manifest = ("conformance/v1/manifest.json",)
        self.check()
        self.check(manifests=manifest, **suite)
        for name, kw in {"no directory": {"dirs": ()}, "suite missing": suite,
                         "suite not expected": {"manifests": manifest}}.items():
            with self.subTest(name), self.assertRaises(combos.TableError):
                self.check(**kw)
