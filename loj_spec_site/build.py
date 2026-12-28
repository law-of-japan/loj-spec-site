"""Build the reading site for LoJ spec combinations (組) from a loj-spec checkout.

  python -m loj_spec_site.build --spec ../loj-spec --out dist [--config config.json] [--no-pdf]

The spec text is read with `git show <ref>:<path>`, so the checkout needs the tags and the
draft ref named in the config (default origin/main). Nothing in the checkout is modified.
"""
import argparse
import html
import json
import platform
import posixpath
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path
from urllib.parse import unquote

from markdown_it import MarkdownIt

from . import combos, diffs

ASSETS = Path(__file__).parent / "assets"
README = "spec/README.md"
GLOSSARY = "docs/glossary.md"
REQ_RE = re.compile(r"^([A-Z]+-\d+)\s+(.*)$")
KEYWORDS = re.compile(r"\b(MUST NOT|MUST|SHOULD NOT|SHOULD|MAY)\b")


# ---------------------------------------------------------------- helpers
class Spec:
    """Read-only access to a loj-spec git checkout."""

    def __init__(self, path):
        self.path = str(path)

    def git(self, *args):
        return subprocess.run(["git", "-C", self.path, *args], check=True,
                              capture_output=True).stdout.decode("utf-8")

    def show(self, ref, path):
        return self.git("show", f"{ref}:{path}")

    def ls_md(self, ref, d):
        return sorted(p for p in self.git("ls-tree", "--name-only", ref, f"{d}/").split() if p.endswith(".md"))

    def has_path(self, ref, path):
        return subprocess.run(["git", "-C", self.path, "cat-file", "-e", f"{ref}:{path}"],
                              capture_output=True).returncode == 0

    def has_ref(self, ref):
        return subprocess.run(["git", "-C", self.path, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"],
                              capture_output=True).returncode == 0


def slugify(text):
    """GitHub-style heading anchor."""
    out = []
    for ch in text.strip().lower():
        cat = unicodedata.category(ch)
        if ch == " ":
            out.append("-")
        elif ch in "-_" or cat[0] in "LN" or cat == "Mn":
            out.append(ch)
    return "".join(out)


def plain(md_inline):
    s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", md_inline)
    return s.replace("`", "").replace("**", "")


def keywords(h):
    parts = re.split(r"(<code>.*?</code>|<pre>.*?</pre>|<[^>]+>)", h, flags=re.S)
    return "".join(p if p.startswith("<") else KEYWORDS.sub(r'<span class="kw">\1</span>', p) for p in parts)


def glossary_row_ids(inner, row_ids):
    def repl(mo):
        name = mo.group(1)
        if name in row_ids:
            return f'<tr id="{row_ids[name]}">\n<td>{name}</td>'
        return mo.group(0)

    return re.sub(r"<tr>\n<td>([^<]*)</td>", repl, inner)


def find_browser(explicit=None):
    if explicit:
        return explicit
    candidates = []
    if platform.system() == "Windows":
        candidates += [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                       r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                       r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    return next((c for c in candidates if Path(c).exists()), None)


def print_pdf(browser, html_path, pdf_path):
    args = [browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
            f"--print-to-pdf={Path(pdf_path).resolve()}"]
    if platform.system() == "Linux":
        args.append("--no-sandbox")  # GitHub's Ubuntu runners block the Chrome sandbox
    args.append(Path(html_path).resolve().as_uri())
    subprocess.run(args, check=True, capture_output=True)


md = MarkdownIt("commonmark", {"html": False}).enable("table")


# ---------------------------------------------------------------- states of the versions
STATE_ROW = re.compile(r"^\|\s*\[[^\]]*\]\(([^)/]+(?:/[^)/]+)?)/[^)/]+\.md\)[^|]*\|(.*)\|\s*$")


def version_states(readme):
    """{version directory: 草案・公開・凍結}, from the two tables of spec/README.md that define the states."""
    states = {}
    for line in readme.splitlines():
        m = STATE_ROW.match(line)
        if not m:
            continue
        for cell in m.group(2).split("|"):
            found = re.match(r"\s*(草案|公開|凍結)(?=。|\s|$)", cell)
            if found:
                states["spec/" + m.group(1)] = found.group(1)
    return states


def check_states(cfg, states):
    """Stop the build when the config treats a version as something other than what loj-spec says it is.

    Published versions are read from tags and shown as such; drafts are read from {draft} and called 草案."""
    errors = []

    def state(where, d):
        if d not in states:
            errors.append(f"{where}: {d} の状態が{README}の表にない")
        return states.get(d)

    for combo in cfg["combinations"]:
        name = combo["name"]
        for p in combo["parts"]:
            if state(name, p["dir"]) == "草案":
                errors.append(f"{name}: {p['dir']} は草案なので、ページの章にできない")
        for d in combo.get("diffs", []):
            where = f"{name}の差分 {d['key']}"
            has_draft = False
            for v in (d["old"], d["new"]):
                is_draft = state(where, v["dir"]) == "草案"
                has_draft |= is_draft
                if is_draft != (v["ref"] == "{draft}"):
                    errors.append(f"{where}: {v['dir']} は{states.get(v['dir'])}なのに、{v['ref']} から読んでいる")
            shown = " ".join([d["title"], d["note"], d["old"]["label"], d["new"]["label"], *d["badge"].values()])
            if ("草案" in shown) != has_draft:
                errors.append(f"{where}: 「草案」の表示が版の状態と食い違う")
    if errors:
        sys.exit("config.jsonがloj-specの版の状態と食い違う:\n" + "\n".join(f"- {e}" for e in errors))


# ---------------------------------------------------------------- one combination
class Doc:
    def __init__(self, spec, ref, path, part, anchor):
        self.path, self.part, self.anchor = path, part, anchor
        self.src = spec.show(ref, path)
        self.tokens = md.parse(self.src)
        self.title = next(self.tokens[i + 1].content for i, t in enumerate(self.tokens)
                          if t.type == "heading_open" and t.tag == "h1")
        self.sections = []  # (anchor, req_id or None, name)


def build_combination(spec, cfg, combo, out_dir, draft_ref):
    tag = combo["tag"]
    repo_url = cfg["repoUrl"]
    parts = combo["parts"]
    commit = spec.git("rev-parse", f"{tag}^{{commit}}").strip()
    date = spec.git("show", "-s", "--format=%cs", f"{tag}^{{commit}}").strip()
    draft_short = spec.git("rev-parse", "--short", draft_ref).strip()
    draft_label = f"main {draft_short} 時点の草案"

    # documents
    docs = [Doc(spec, tag, README, None, "entry")]
    part_docs = {}
    for p in parts:
        part_docs[p["key"]] = []
        for i, path in enumerate(spec.ls_md(tag, p["dir"]), 1):
            d = Doc(spec, tag, path, p["key"], f"{p['key']}-{i:02d}")
            docs.append(d)
            part_docs[p["key"]].append(d)
    glossary = Doc(spec, tag, GLOSSARY, None, "glossary")
    docs.append(glossary)

    # anchors
    anchors = {}
    for d in docs:
        anchors[(d.path, "")] = d.anchor
        n = 0
        for i, t in enumerate(d.tokens):
            if t.type != "heading_open" or t.tag == "h1":
                continue
            title = d.tokens[i + 1].content
            m = REQ_RE.match(title) if d.part else None
            if t.tag == "h2" and m:
                a = m.group(1)
            else:
                n += 1
                a = f"{d.anchor}-{n}"
            t.attrSet("id", a)
            anchors[(d.path, slugify(title))] = a
            if t.tag == "h2":
                d.sections.append((a, m.group(1) if m else None, m.group(2) if m else title))

    def resolve(cur, href):
        if re.match(r"^[a-z]+:", href):
            return href, True
        target, _, frag = href.partition("#")
        frag = unquote(frag)
        tpath = posixpath.normpath(posixpath.join(posixpath.dirname(cur), target)) if target else cur
        if (tpath, frag) in anchors:
            return "#" + anchors[(tpath, frag)], False
        if (tpath, "") in anchors and not frag:
            return "#" + anchors[(tpath, "")], False
        kind = "tree" if not posixpath.splitext(tpath)[1] else "blob"
        return f"{repo_url}/{kind}/{tag}/{tpath}" + (f"#{frag}" if frag else ""), True

    # conformance cases
    cases_by_req = {}
    for p in parts:
        if "conformance" not in p:  # a version without a suite of its own (common/v1alpha2)
            continue
        for c in json.loads(spec.show(tag, f"{p['conformance']}/manifest.json"))["cases"]:
            inp = c.get("input", {})
            path = next((v for v in inp.values() if isinstance(v, str) and "/" in v), None)
            for r in c.get("requirements", []):
                cases_by_req.setdefault(r, []).append({
                    "id": c["id"], "title": c.get("title", ""), "success": c.get("success"),
                    "check": c.get("check", ""),
                    "url": f"{repo_url}/tree/{tag}/{posixpath.dirname(path)}" if path else None,
                })

    # glossary terms
    terms, row_ids = {}, {}
    for line in glossary.src.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 4 or cells[0] == "用語" or set(cells[0]) <= set("-"):
            continue
        name, meaning = cells[0], plain(cells[2])
        rid = "term-" + slugify(name)
        row_ids[name] = rid
        for surface in plain(name).split("、"):
            surface = surface.strip()
            if len(surface) >= 2 and surface not in terms:
                terms[surface] = (meaning, rid)
    term_re = re.compile("|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True))) if terms else None

    def add_terms(section_html):
        if term_re is None:
            return section_html
        used, out = set(), []
        depth = dict.fromkeys(("code", "a", "pre", "h2", "h3", "h4", "summary", "th"), 0)
        for piece in re.split(r"(<[^>]+>)", section_html):
            if piece.startswith("<"):
                m = re.match(r"<(/?)(\w+)", piece)
                if m and m.group(2) in depth:
                    depth[m.group(2)] += -1 if m.group(1) else 1
                out.append(piece)
                continue
            if any(depth.values()):
                out.append(piece)
                continue

            def rep(mo):
                t = mo.group(0)
                if t in used:
                    return t
                used.add(t)
                meaning, rid = terms[t]
                return f'<a class="term" href="#{rid}" data-def="{html.escape(meaning)}">{t}</a>'
            out.append(term_re.sub(rep, piece))
        return "".join(out)

    # diffs
    def fill(s):
        return s.replace("{tag}", tag).replace("{draft}", draft_ref).replace("{draftLabel}", draft_label)

    pairs = []
    for d in combo.get("diffs", []):
        pairs.append({**d, "old": (fill(d["old"]["ref"]), d["old"]["dir"], fill(d["old"]["label"])),
                      "new": (fill(d["new"]["ref"]), d["new"]["dir"], fill(d["new"]["label"]))})
    if combo.get("publishedFixes"):
        note = (f"{combo['name']}の公開（タグ {tag}）の後に、main（{draft_short}）で加えた修正。"
                "公開した版には、意味を変えない修正（誤字、リンク、説明の補足）だけを行う。")
        for p in parts:
            pairs.append({
                "key": f"pub-{p['key']}", "title": f"公開後の修正: {p['label']}（{p['dir'].removeprefix('spec/')}）",
                "old": (tag, p["dir"], f"タグ {tag}"), "new": (draft_ref, p["dir"], f"main {draft_short}"),
                "side": "old", "note": note,
                "badge": {"changed": f"公開後に修正（main {draft_short}）",
                          "renamed": f"公開後に名前の変更（main {draft_short}）"}})
    diff_article, diff_nav, diff_badges, diff_search = diffs.build(pairs, spec.show, spec.ls_md, None)

    def badge_html(rid):
        bs = diff_badges.get(rid, [])
        if not bs:
            return ""
        return '<div class="dbadges">' + "".join(
            f'<a class="dbadge {cls}" href="#{a}">{html.escape(t)}</a>' for t, a, cls in bs) + "</div>"

    labels = {p["key"]: p for p in parts}

    def doc_label(d):
        if d.part is None:
            return "参考" if d is glossary else "入口"
        p = labels[d.part]
        return f"{p['label']} · {p['dir'].removeprefix('spec/')}"

    search_index = []

    def render_doc(d, chapter_no):
        for t in d.tokens:
            if t.type == "inline":
                for ch in t.children or []:
                    if ch.type == "link_open":
                        href, ext = resolve(d.path, ch.attrGet("href"))
                        ch.attrSet("href", href)
                        if ext:
                            ch.attrSet("class", "ext")
                            ch.attrSet("target", "_blank")
        chunks, cur = [], []
        for t in d.tokens:
            if t.type == "heading_open" and t.tag == "h2":
                chunks.append(cur)
                cur = []
            cur.append(t)
        chunks.append(cur)

        pieces = []
        for ci, chunk in enumerate(chunks):
            if not chunk:
                continue
            head = chunk[0]
            if head.type == "heading_open" and head.tag == "h2":
                sid = head.attrGet("id")
                title = chunk[1].content
                m = REQ_RE.match(title) if d.part else None
                name = m.group(2) if m else title
                inner = md.renderer.render(chunk[3:], md.options, {})
                sec_no = f"{chapter_no}.{ci}" if chapter_no else ""
                if m:
                    rid = m.group(1)
                    cs = cases_by_req.get(rid, [])
                    case_html = ""
                    if cs:
                        ok = sum(1 for c in cs if c["success"])
                        items = "".join(
                            f'<li><a href="{c["url"]}" target="_blank" class="ext">{c["id"]}</a>'
                            f'<span class="badge {"ok" if c["success"] else "ng"}">{"正例" if c["success"] else "負例"}</span>'
                            f'<span class="lvl">{html.escape(str(c["check"]))}</span>{html.escape(c["title"])}</li>'
                            for c in cs)
                        case_html = (f'<details class="cases"><summary>適合ケース {len(cs)}件'
                                     f'（正例 {ok}・負例 {len(cs) - ok}）</summary><ul>{items}</ul></details>')
                    head_html = (f'<h3><span class="secno">{sec_no}</span>'
                                 f'<a class="rid" href="#{rid}" title="この要件へのリンク">{rid}</a>'
                                 f'<span class="rname">{html.escape(name)}</span></h3>')
                    pieces.append(f'<section class="req" id="{sid}">{head_html}{badge_html(rid)}'
                                  f'{keywords(add_terms(inner))}{case_html}</section>')
                else:
                    head_html = (f'<h3><span class="secno">{sec_no}</span>'
                                 f'<a class="plink" href="#{sid}">{html.escape(name)}</a></h3>')
                    if d is glossary:
                        body = glossary_row_ids(inner, row_ids)
                    else:
                        body = keywords(add_terms(inner) if d.part else inner)
                    pieces.append(f'<section class="sec" id="{sid}">{head_html}{body}</section>')
                text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", inner)).strip()
                search_index.append({"a": sid, "id": m.group(1) if m else "", "t": name,
                                     "c": doc_label(d), "x": html.unescape(text)[:1500]})
            else:
                h1i = next(i for i, t in enumerate(chunk) if t.type == "heading_open" and t.tag == "h1")
                lead = md.renderer.render(chunk[h1i + 3:], md.options, {})
                lead = keywords(add_terms(lead) if d.part else lead)
                no = f'<span class="secno">{chapter_no}</span>' if chapter_no else ""
                pieces.append(f'<header class="chap-head"><div class="crumb">{doc_label(d)}</div>'
                              f'<h2 id="{d.anchor}">{no}{html.escape(d.title)}</h2>'
                              f'<a class="src ext" target="_blank" href="{repo_url}/blob/{tag}/{d.path}">原文（{d.path}）</a>'
                              f'{lead}</header>')
                text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", lead)).strip()
                search_index.append({"a": d.anchor, "id": "", "t": d.title, "c": doc_label(d),
                                     "x": html.unescape(text)[:1500]})
        return f'<article class="chapter" id="art-{d.anchor}">{"".join(pieces)}</article>'

    articles = [render_doc(docs[0], "")]
    nav = ['<li class="nav-doc"><a href="#entry">規範仕様の入口</a></li>']
    for p in parts:
        sub = []
        for ci, d in enumerate(part_docs[p["key"]], 1):
            articles.append(render_doc(d, str(ci)))
            reqs = "".join(f'<li><a href="#{a}">{f"<code>{r}</code> " if r else ""}{html.escape(n)}</a></li>'
                           for a, r, n in d.sections)
            sub.append(f'<li class="nav-doc"><details><summary><a href="#{d.anchor}">'
                       f'<span class="secno">{ci}</span>{html.escape(d.title)}</a></summary><ul>{reqs}</ul></details></li>')
        nav.append(f'<li class="nav-part"><div class="part-label">{p["label"]}<span>{p["dir"].removeprefix("spec/")}</span></div>'
                   f'<ul>{"".join(sub)}</ul></li>')
    nav += [draft_part_nav(p, repo_url) for p in combo.get("draftParts", [])]
    articles.append(render_doc(glossary, ""))
    nav.append('<li class="nav-doc"><a href="#glossary">用語集（参考）</a></li>')
    nav.append('<li class="nav-doc"><a href="#req-index">要件の索引</a></li>')
    nav.append(diff_nav)

    rows = []
    for p in parts:
        for d in part_docs[p["key"]]:
            for a, r, n in d.sections:
                if r:
                    cnt = len(cases_by_req.get(r, []))
                    rows.append(f'<tr><td><a href="#{a}"><code>{r}</code></a></td><td>{html.escape(n)}</td>'
                                f'<td>{p["label"]}</td><td class="num">{cnt or "—"}</td></tr>')
    articles.append(
        '<article class="chapter" id="art-req-index"><header class="chap-head"><div class="crumb">索引</div>'
        f'<h2 id="req-index">要件の索引</h2><p>{combo["name"]}の要件の一覧である。適合ケースの数は、各manifest.jsonの'
        '<code>requirements</code>に要件IDを挙げたケースを数えたもの。</p></header>'
        '<table class="index"><thead><tr><th>要件ID</th><th>名前</th><th>種類</th><th>適合ケース</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></article>')
    articles.append(diff_article)
    search_index.extend(diff_search)

    page = (ASSETS / "template.html").read_text(encoding="utf-8")
    for k, v in {
        "{{CSS}}": site_css(),
        "{{THEME}}": (ASSETS / "theme.js").read_text(encoding="utf-8"),
        "{{FOOTER}}": FOOTER,
        "{{JS}}": (ASSETS / "site.js").read_text(encoding="utf-8"),
        "{{NAV}}": "".join(nav),
        "{{MAIN}}": "".join(articles),
        "{{INDEX}}": json.dumps(search_index, ensure_ascii=False).replace("</", "<\\/"),
        "{{KUMI}}": combo["name"], "{{TAG}}": tag, "{{COMMIT}}": commit[:7], "{{DATE}}": date,
        "{{DRAFTS}}": draft_parts_note(combo, repo_url),
        "{{REPO}}": repo_url, "{{PDF}}": f"loj-{combo['slug']}.pdf",
    }.items():
        page = page.replace(k, v)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(page, encoding="utf-8")
    n_req = sum(1 for d in docs for s in d.sections if s[1])
    return {"slug": combo["slug"], "name": combo["name"], "tag": tag, "commit": commit[:7], "date": date,
            "parts": [p["dir"].removeprefix("spec/") for p in parts],
            "docs": len(docs), "requirements": n_req, "terms": len(terms)}


def draft_part_link(p, repo_url):
    d = html.escape(p["dir"])
    return f'<a class="ext" target="_blank" href="{repo_url}/tree/main/{d}">{d.removeprefix("spec/")}</a>'


def draft_part_nav(p, repo_url):
    return (f'<li class="nav-part"><div class="part-label">{html.escape(p["label"])}<span>草案</span></div>'
            f'<ul><li class="nav-doc">{draft_part_link(p, repo_url)}</li></ul></li>')


def draft_parts_note(combo, repo_url):
    """Say which kinds have only a draft for this 組: a page never mixes published chapters with drafts."""
    ps = combo.get("draftParts", [])
    if not ps:
        return ""
    items = "、".join(f'{html.escape(p["label"])}（{draft_part_link(p, repo_url)}）' for p in ps)
    return ('<div class="notice" role="note"><strong class="notice-head">草案の章は載せていない</strong>'
            f'{html.escape(combo["name"])}で使う版が草案である{items}は、本ページに含めない。'
            'loj-specの<code>main</code>にある草案を読む。草案は今後も変わりうる。</div>')


FOOTER = ('<footer class="site-foot"><p>本サイトの見た目は、<a class="ext" target="_blank" href="https://design.digital.go.jp/dads/">デジタル庁デザインシステム</a>のデザイントークンを用い、本サイトに合わせて加工したものである（暗い配色は本サイト独自）。本サイトはデジタル庁が作成したものではない。</p></footer>')


def site_css():
    """The page's CSS: the vendored DADS design tokens, then the site's own rules that use them."""
    return "\n".join((ASSETS / name).read_text(encoding="utf-8") for name in ("dads/tokens.css", "site.css"))


def landing_item(b):
    """One 組 on the landing page, as a DADS resource list item: the title links to its page, the PDF sits aside."""
    e = lambda v: html.escape(str(v))
    slug, name = e(b["slug"]), e(b["name"])
    pdf = (f'<div class="resource-sub"><a href="{slug}/loj-{slug}.pdf" aria-label="{name}のPDF">PDF</a></div>'
           if b.get("pdf") else "")
    versions = "・".join(f"<code>{e(v)}</code>" for v in b.get("parts", []))
    versions = f'<p class="resource-support">{versions}</p>' if versions else ""
    return (f'<li class="resource"><div class="resource-body"><div class="resource-contents">'
            f'<h2 class="resource-title"><a href="{slug}/">{name}</a></h2>'
            f'<p class="resource-label"><code>{e(b.get("loj", b["tag"]))}</code></p>'
            f'<p class="resource-support">要件 {e(b["requirements"])}件 · タグ <code>{e(b["tag"])}</code> · commit <code>{e(b["commit"])}</code>（{e(b["date"])}）</p>'
            f'{versions}'
            f'</div>{pdf}</div></li>')


def version_link(kind, version, states, repo_url):
    """A version's text: a published one at its own tag, a draft on main."""
    d = combos.directory(kind, version)
    ref = "main" if states.get(d) == "草案" else f"{kind}/{version}"
    return (f'<a class="ext" target="_blank" href="{html.escape(f"{repo_url}/tree/{ref}/{d}")}">'
            f'<code>{html.escape(f"{kind}/{version}")}</code></a>')


def pageless_item(combo, paged, states, repo_url):
    """A 組 without a page. paged: [(row of the table, config entry)] of the 組 that have one.

    It is described by what differs from the closest page, or, with no page of the same loj version,
    by links to each of its versions."""
    near = combos.nearest(combo, [row for row, _ in paged])
    link = lambda kind, v: version_link(kind, v, states, repo_url)
    label = lambda kind: combos.KINDS[kind][2]
    if near is None:
        text = "ページはない。各版の本文: " + "、".join(
            f"{label(k)} {link(k, combo['versions'][k])}" for k in combos.KINDS if k in combo["versions"])
    else:
        entry = next(c for row, c in paged if row is near)
        slug = html.escape(entry["slug"])
        diffs_by_dirs = {frozenset((d["old"]["dir"], d["new"]["dir"])): d["key"] for d in entry.get("diffs", [])}
        items = []
        for kind, v in combos.differences(combo, near):
            if v is None:
                items.append(f"{label(kind)}を使わない")
                continue
            item = f"{label(kind)}が{link(kind, v)}"
            old = near["versions"].get(kind)
            key = old and diffs_by_dirs.get(frozenset((combos.directory(kind, old), combos.directory(kind, v))))
            if key:
                item += f'（<a href="{slug}/#diff-{html.escape(key)}">差分</a>）'
            items.append(item)
        text = f'ページはない。<a href="{slug}/">組{near["number"]}</a>との違い: ' + "、".join(items)
    state = " · 草案" if combo["draft"] else ""
    return (f'<li class="resource"><div class="resource-body"><div class="resource-contents">'
            f'<h2 class="resource-title">組{combo["number"]}</h2>'
            f'<p class="resource-label"><code>loj/{html.escape(combo["versions"]["loj"])}</code>{state}</p>'
            f'<p class="resource-support">{text}</p></div></div></li>')


def pageless_items(table, entries, states, repo_url):
    """Every 組 of the table that has no page: published ones first, then drafts, each in table order."""
    paged = [(table[c["number"]], c) for c in entries]
    numbers = {c["number"] for c in entries}
    rest = sorted((c for n, c in table.items() if n not in numbers), key=lambda c: c["draft"])
    return "".join(pageless_item(c, paged, states, repo_url) for c in rest)


ICONS = ("favicon.ico", "favicon.svg", "apple-touch-icon.png")


def write_icons(out):
    for name in ICONS:
        shutil.copyfile(ASSETS / name, out / name)


def write_landing(out, built, repo_url, pageless=""):
    items = "".join(landing_item(b) for b in built) + pageless
    page = (ASSETS / "landing.html").read_text(encoding="utf-8")
    page = page.replace("{{CSS}}", site_css()).replace("{{THEME}}", (ASSETS / "theme.js").read_text(encoding="utf-8"))
    page = page.replace("{{FOOTER}}", FOOTER)
    page = page.replace("{{ITEMS}}", items).replace("{{REPO}}", repo_url)
    (out / "index.html").write_text(page, encoding="utf-8")


def utf8_stdout():
    """The progress lines name the 組 in Japanese; Windows consoles and CI runners default to a legacy code page."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--spec", required=True, help="path to a loj-spec git checkout (with tags)")
    ap.add_argument("--out", default="dist")
    ap.add_argument("--config", default=str(Path(__file__).parent.parent / "config.json"))
    ap.add_argument("--browser", help="Chrome/Edge executable for the PDF (default: auto-detect)")
    ap.add_argument("--no-pdf", action="store_true")
    args = ap.parse_args(argv)
    utf8_stdout()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    spec = Spec(args.spec)
    draft_ref = next((r for r in (cfg.get("draftRef", "origin/main"), "main", "HEAD") if spec.has_ref(r)), None)
    if draft_ref is None:
        sys.exit("no draft ref found in the loj-spec checkout")
    readme = spec.show(draft_ref, README)  # the tables are read from main: a tag's table lacks later 組
    states = version_states(readme)
    try:
        table = combos.read(readme)
        cfg["combinations"] = [combos.resolve(c, table, states, cfg.get("withoutSuite", []))
                               for c in cfg["combinations"]]
        for combo in cfg["combinations"]:
            combos.check_tag(combo, spec)
    except combos.TableError as e:
        sys.exit(f"組の版を決められない: {e}")
    check_states(cfg, states)
    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    browser = None if args.no_pdf else find_browser(args.browser)
    if not args.no_pdf and browser is None:
        sys.exit("no Chrome/Edge found for the PDF; pass --browser or --no-pdf")

    built = []
    for combo in cfg["combinations"]:
        info = build_combination(spec, cfg, combo, out / combo["slug"], draft_ref)
        if browser:
            print_pdf(browser, out / combo["slug"] / "index.html", out / combo["slug"] / f"loj-{combo['slug']}.pdf")
            info["pdf"] = True
        info["loj"] = f"loj/{table[combo['number']]['versions']['loj']}"
        built.append(info)
        print(f"{info['name']}: {info['docs']} docs, {info['requirements']} requirements, "
              f"{info['terms']} terms" + (", PDF" if info.get("pdf") else ""))
    write_landing(out, built, cfg["repoUrl"], pageless_items(table, cfg["combinations"], states, cfg["repoUrl"]))
    write_icons(out)
    (out / ".nojekyll").write_text("", encoding="utf-8")


if __name__ == "__main__":
    main()
