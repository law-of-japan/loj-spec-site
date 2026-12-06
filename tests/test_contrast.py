"""Contrast of the site's main color pairs, in the light (DADS) and the dark (the site's own) schemes.

The colors are read from the CSS itself: the role variables of site.css (--ink, --accent, ...) are
resolved through the vendored DADS tokens (assets/dads/tokens.css). The thresholds are those of DADS
and WCAG 2.2: 4.5:1 for text, 3:1 for the boundaries of controls and the focus indicator.
"""
import re
import unittest
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "loj_spec_site" / "assets"
TOKENS = (ASSETS / "dads" / "tokens.css").read_text(encoding="utf-8")
SITE = (ASSETS / "site.css").read_text(encoding="utf-8")

DARK = "@media screen and (prefers-color-scheme: dark)"
SYSTEM_DARK = 'html:not([data-theme="light"]) {'
EXPLICIT_DARK = 'html[data-theme="dark"] {'
DECL = re.compile(r"(--[\w-]+|[A-Za-z][-\w]*)\s*:\s*([^;]*)")
BLOCK = re.compile(r"\{([^}]*)\}")
VAR = re.compile(r"^var\((--[\w-]+)\)$")


def _strip_comments(block):
    return re.sub(r"/\*.*?\*/", "", block, flags=re.S)


def declarations(block):
    return {k.strip(): v.strip() for k, v in DECL.findall(_strip_comments(block)) if k.startswith("--")}


def all_declarations(block):
    return {k.strip(): v.strip() for k, v in DECL.findall(_strip_comments(block))}


def first_block(css, start=0):
    m = BLOCK.search(css, start)
    if m is None:
        raise ValueError(f"no declaration block at or after offset {start}")
    return m.group(1)


def selector_block(css, selector):
    marker = css.index(selector) + len(selector) - 1
    return first_block(css, marker)


def root_block(css, start=0):
    m = re.compile(r":root\s*\{([^}]*)\}").search(css, start)
    if m is None:
        raise ValueError(f"no :root block at or after offset {start}")
    return m.group(1)


def scheme(dark):
    tokens = declarations(root_block(TOKENS))
    roles = declarations(root_block(SITE))
    if dark:
        roles.update(declarations(selector_block(SITE, SYSTEM_DARK)))
        roles.update(declarations(selector_block(SITE, EXPLICIT_DARK)))
    return {**tokens, **roles}


def media_query_at(css, pos):
    at = css.rfind("@media", 0, pos)
    if at < 0:
        return None
    brace = css.index("{", at)
    return re.sub(r"\s+", " ", css[at + len("@media"):brace]).strip()


def resolve(env, name, seen=()):
    if name in seen:
        raise ValueError(f"circular reference: {name}")
    if name not in env:
        raise KeyError(f"undefined: {name}")
    value = env[name]
    m = VAR.match(value)
    return resolve(env, m.group(1), (*seen, name)) if m else value


def luminance(hex_color):
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        raise ValueError(f"not an opaque #rrggbb color: {hex_color}")

    def channel(c):
        c = int(c, 16) / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(h[i:i + 2]) for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# (foreground, background, where it is used)
TEXT_PAIRS = [
    ("--ink", "--bg", "本文（地）"), ("--ink", "--paper", "本文（章）"),
    ("--muted", "--bg", "補助の文字（地）"), ("--muted", "--paper", "補助の文字（章）"),
    ("--link", "--paper", "リンク"), ("--link", "--bg", "リンク（地）"),
    ("--link-visited", "--paper", "訪問済みのリンク"), ("--link-hover", "--paper", "リンク（hover）"),
    ("--link-active", "--paper", "リンク（押下）"),
    ("--accent", "--paper", "強調の文字"), ("--accent", "--accent-soft", "要件ID・現在の節"),
    ("--ink", "--accent-soft", "目次のhover"), ("--muted", "--accent-soft", "目次の節のhover"), ("--paper", "--accent", "組のラベル"),
    ("--ink", "--code-bg", "コード"), ("--ink", "--mark", "検索の一致"),
    ("--ok", "--ok-bg", "正例・追加"), ("--ng", "--ng-bg", "負例・削除"), ("--warn", "--warn-bg", "変更"),
    ("--ok", "--paper", "差分のバッジ（追加）"), ("--ng", "--paper", "差分のバッジ（削除）"),
    ("--warn", "--paper", "差分のバッジ（変更）"),
    ("--ink", "--ok-bg", "差分の挿入行"), ("--ink", "--ng-bg", "差分の削除行"),
    ("--current-ink", "--current-bg", "目次・検索結果の現在の項目"),
    ("--ink", "--hover-bg", "目次の項目のhover"), ("--muted", "--hover-bg", "目次の節のhover（項目の背景）"),
    ("--ink-strong", "--surface", "表の見出しのセル"), ("--ink", "--paper", "表のセル"),
    ("--ink", "--info-bg", "注釈ブロックの文字"), ("--link", "--info-bg", "注釈ブロックのリンク"),
    ("--link-visited", "--info-bg", "注釈ブロックの訪問済みのリンク"),
    ("--muted", "--paper", "目次の開閉の印"), ("--accent", "--paper", "ディスクロージャーの印"),
    ("--button", "--paper", "ボタンの文字"), ("--button-hover", "--button-hover-bg", "ボタンの文字（hover）"),
    ("--button-active", "--button-active-bg", "ボタンの文字（押下）"),
]
NON_TEXT_PAIRS = [
    ("--border", "--paper", "入力欄・チップの枠"), ("--border", "--bg", "入力欄の枠（地）"),
    ("--info-border", "--info-bg", "注釈ブロックの枠"), ("--info-border", "--paper", "注釈ブロックの枠（外側）"),
    ("--ok", "--ok-bg", "チップの枠（正例・追加）"), ("--ng", "--ng-bg", "チップの枠（負例・削除）"),
    ("--warn", "--warn-bg", "チップの枠（変更）"),
    ("--button", "--paper", "ボタンの枠（ヘッダー）"), ("--button", "--bg", "ボタンの枠（入口のページの地）"),
]


class ContrastTest(unittest.TestCase):
    def check(self, dark):
        env = scheme(dark)
        for fg, bg, where, minimum in ([(*p, 4.5) for p in TEXT_PAIRS] + [(*p, 3.0) for p in NON_TEXT_PAIRS]):
            with self.subTest(dark=dark, pair=f"{fg} on {bg}", where=where):
                ratio = contrast(resolve(env, fg), resolve(env, bg))
                self.assertGreaterEqual(ratio, minimum, f"{where}: {ratio:.2f}:1")
        # the focus indicator is a black outline with a yellow ring: one of them must stand out
        for bg in ("--bg", "--paper"):
            with self.subTest(dark=dark, focus_on=bg):
                ratio = max(contrast(resolve(env, c), resolve(env, bg)) for c in ("--focus-outline", "--focus-ring"))
                self.assertGreaterEqual(ratio, 3.0)

    def test_light(self):
        self.check(dark=False)

    def test_dark(self):
        self.check(dark=True)

    def test_dark_scheme_overrides_every_color_role(self):
        light = declarations(root_block(SITE))
        system = declarations(selector_block(SITE, SYSTEM_DARK))
        explicit = declarations(selector_block(SITE, EXPLICIT_DARK))
        fixed = {"--focus-ring", "--focus-outline"}  # DADS: never changed
        colors = {k for k, v in light.items() if "color" in v} - fixed
        for name, dark in (("system", system), ("explicit", explicit)):
            with self.subTest(dark_scheme=name):
                self.assertEqual(sorted(colors - dark.keys()), [])

    def test_dark_scheme_blocks_declare_the_same_values(self):
        system = all_declarations(selector_block(SITE, SYSTEM_DARK))
        explicit = all_declarations(selector_block(SITE, EXPLICIT_DARK))
        self.assertNotEqual({}, system)
        self.assertEqual(system, explicit)

    def test_every_token_used_exists(self):
        tokens = declarations(root_block(TOKENS))
        for name in ("site.css", "landing.html"):
            css = (ASSETS / name).read_text(encoding="utf-8")
            used = set(re.findall(r"var\((--(?:color|font|line-height|border-radius|elevation)[\w-]*)\)", css))
            with self.subTest(file=name):
                self.assertEqual(sorted(used - tokens.keys()), [])

    def test_dark_scheme_is_for_screens_only(self):
        # 印刷時は常に明るい配色を使うので、暗色指定は画面専用メディア内だけに入れる
        queries = re.findall(r"@media[^{]*prefers-color-scheme:\s*dark[^{]*\{", SITE)
        self.assertEqual([q for q in queries if not q.startswith(DARK)], [])
        self.assertIn(SYSTEM_DARK, SITE)
        self.assertIn(EXPLICIT_DARK, SITE)
        bad = []
        for selector in (SYSTEM_DARK, EXPLICIT_DARK):
            for m in re.finditer(re.escape(selector), SITE):
                query = media_query_at(SITE, m.start()) or ""
                if not query.startswith("screen") or "print" in query:
                    bad.append((SITE[m.start(): m.start() + len(selector)].strip(), query))
        self.assertEqual([], bad)

    def test_no_raw_color_values(self):
        # colors are written by role and resolved through the tokens, so that the tests above see them
        for name in ("site.css", "landing.html", "template.html", "theme.js"):
            text = (ASSETS / name).read_text(encoding="utf-8")
            with self.subTest(file=name):
                self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(", text), [])


class ContrastFormulaTest(unittest.TestCase):
    def test_known_values(self):
        self.assertAlmostEqual(contrast("#000000", "#ffffff"), 21.0, places=2)
        self.assertAlmostEqual(contrast("#ffffff", "#ffffff"), 1.0, places=2)
        self.assertAlmostEqual(contrast("#767676", "#ffffff"), 4.54, places=2)


if __name__ == "__main__":
    unittest.main()
