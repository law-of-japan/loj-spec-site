"""Requirement-level diffs between spec versions.

Sections are matched by requirement ID (## <ID> <name>); other ## sections by heading text,
and each chapter's lead text by its # title. Link targets are dropped before comparing,
so a change of only a link's target is not shown.
"""
import html
import re
from difflib import SequenceMatcher

REQ_RE = re.compile(r"^([A-Z]+-\d+)(?:\s+(.*))?$")
LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")


def split_sections(files):
    """files: list of (path, text) -> ordered list of dicts."""
    out = []
    for path, text in files:
        fence = False
        cur = None
        chapter = ""
        for line in text.splitlines():
            if line.lstrip().startswith("```"):
                fence = not fence
            if not fence and (line.startswith("# ") or line.startswith("## ")):
                if line.startswith("# "):
                    chapter = line[2:].strip()
                    cur = {"key": "lead:" + re.sub(r"v\d+(alpha|beta)\d+", "vX", chapter), "id": None, "title": "（章の前書き）", "chapter": chapter,
                           "file": path, "lines": []}
                else:
                    t = line[3:].strip()
                    m = REQ_RE.match(t)
                    cur = {"key": m.group(1) if m else "sec:" + t, "id": m.group(1) if m else None,
                           "title": (m.group(2) or "") if m else t, "chapter": chapter, "file": path, "lines": []}
                out.append(cur)
                continue
            if cur is not None:
                cur["lines"].append(line)
    for s in out:
        s["norm"] = normalize(s["lines"])
    return out


def normalize(lines):
    res = []
    for ln in lines:
        ln = LINK_RE.sub(r"\1", ln).rstrip()
        if ln == "" and (not res or res[-1] == ""):
            continue
        res.append(ln)
    while res and res[-1] == "":
        res.pop()
    return res


def inline_diff(a, b):
    sm = SequenceMatcher(None, a, b, autojunk=False)
    out = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            out.append(html.escape(a[i1:i2]))
        if op in ("delete", "replace"):
            out.append(f"<del>{html.escape(a[i1:i2])}</del>")
        if op in ("insert", "replace"):
            out.append(f"<ins>{html.escape(b[j1:j2])}</ins>")
    return "".join(out)


def line_diff(a, b, context=1):
    sm = SequenceMatcher(None, a, b, autojunk=False)
    rows = []  # (cls, html)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            for k in range(i1, i2):
                rows.append(("ctx", html.escape(a[k])))
        elif op == "replace":
            olds, news = a[i1:i2], b[j1:j2]
            n = min(len(olds), len(news))
            for k in range(n):
                if SequenceMatcher(None, olds[k], news[k], autojunk=False).ratio() >= 0.45:
                    rows.append(("mod", inline_diff(olds[k], news[k])))
                else:
                    rows.append(("del", html.escape(olds[k])))
                    rows.append(("ins", html.escape(news[k])))
            for k in olds[n:]:
                rows.append(("del", html.escape(k)))
            for k in news[n:]:
                rows.append(("ins", html.escape(k)))
        elif op == "delete":
            rows += [("del", html.escape(x)) for x in a[i1:i2]]
        elif op == "insert":
            rows += [("ins", html.escape(x)) for x in b[j1:j2]]
    # keep context lines near changes only
    keep = [False] * len(rows)
    for i, (c, _) in enumerate(rows):
        if c != "ctx":
            for k in range(max(0, i - context), min(len(rows), i + context + 1)):
                keep[k] = True
    out, skipped = [], False
    for i, (c, h) in enumerate(rows):
        if keep[i]:
            out.append(f'<div class="dl {c}">{h or "&nbsp;"}</div>')
            skipped = False
        elif not skipped:
            out.append('<div class="dl gap">⋯</div>')
            skipped = True
    return "".join(out)


def renamed(o, n):
    return bool(o["title"]) and bool(n["title"]) and o["title"] != n["title"]


def compare(old, new):
    """-> list of entries in reading order of the new version, removed ones placed after their predecessor."""
    old_by = {s["key"]: s for s in old}
    new_keys = {s["key"] for s in new}
    entries = []
    for s in new:
        o = old_by.get(s["key"])
        if o is None:
            entries.append(("added", None, s))
        elif o["norm"] != s["norm"]:
            entries.append(("changed", o, s))
        elif renamed(o, s):
            entries.append(("renamed", o, s))
        else:
            entries.append(("same", o, s))
    # removed: insert after the nearest preceding key that still exists
    order = [e[2]["key"] for e in entries]
    for idx, o in enumerate(old):
        if o["key"] in new_keys:
            continue
        pos = len(entries)
        for prev in reversed(old[:idx]):
            if prev["key"] in order:
                pos = order.index(prev["key"]) + 1
                break
        entries.insert(pos, ("removed", o, None))
        order.insert(pos, o["key"])
    return entries


LABEL = {"added": "新設", "removed": "削除", "changed": "変更", "renamed": "名前の変更", "same": "同じ"}


def slug(s):
    return re.sub(r"[^\w-]", "", s.replace(" ", "-"))


def build(pairs, show, ls_md, kumi_dirs):
    """pairs: list of dicts {key,title,note,old:(ref,dir,label),new:(ref,dir,label),side}
    side: 'new' if 組1 holds the new version, 'old' if 組1 holds the old version.
    Returns (article_html, nav_html, badges{req_id: [(text, anchor, cls)]}, search_entries)."""
    articles, nav_items, badges, search = [], [], {}, []
    summary_rows = []
    for p in pairs:
        old = split_sections([(f, show(p["old"][0], f)) for f in ls_md(p["old"][0], p["old"][1])])
        new = split_sections([(f, show(p["new"][0], f)) for f in ls_md(p["new"][0], p["new"][1])])
        entries = compare(old, new)
        counts = {k: sum(1 for e in entries if e[0] == k) for k in LABEL}
        pid = f"diff-{p['key']}"
        blocks = []
        last_chapter = None
        for status, o, n in entries:
            if status == "same":
                continue
            s = n or o
            anchor = f"{pid}-{slug(s['key'].split(':', 1)[-1])}"
            if s["chapter"] != last_chapter:
                blocks.append(f'<h4 class="dchap">{html.escape(s["chapter"])}</h4>')
                last_chapter = s["chapter"]
            name = html.escape((n and n["title"]) or (o and o["title"]) or "")
            if status == "renamed":
                name = f'<del>{html.escape(o["title"])}</del> → <ins>{html.escape(n["title"])}</ins>'
            rid = f'<span class="rid">{s["id"]}</span>' if s["id"] else ""
            if status == "added":
                body = "".join(f'<div class="dl ins">{html.escape(x) or "&nbsp;"}</div>' for x in n["norm"])
            elif status == "removed":
                body = "".join(f'<div class="dl del">{html.escape(x) or "&nbsp;"}</div>' for x in o["norm"])
            elif status == "renamed":
                body = '<div class="dl gap">本文は同じ</div>'
            else:
                body = line_diff(o["norm"], n["norm"])
                if renamed(o, n):
                    name = f'<del>{html.escape(o["title"])}</del> → <ins>{html.escape(n["title"])}</ins>'
            open_attr = "" if status in ("added", "removed") and len(s["norm"]) > 12 else " open"
            blocks.append(
                f'<details class="ditem {status}" id="{anchor}"{open_attr}><summary>'
                f'<span class="dst {status}">{LABEL[status]}</span>{rid}<span class="dname">{name}</span></summary>'
                f'<div class="dbody">{body}</div></details>')
            if s["id"]:
                kumi_side = n if p["side"] == "new" else o
                if kumi_side is not None and kumi_side["id"]:
                    text = p["badge"].get(status)
                    if text:
                        badges.setdefault(s["id"], []).append((text, anchor, status))
            search.append({"a": anchor, "id": s["id"] or "", "t": f'{LABEL[status]}: {s["title"]}',
                           "c": f'差分 · {p["title"]}', "x": " ".join((n or o)["norm"])[:600]})
        summ = "・".join(f"{LABEL[k]} {counts[k]}" for k in ("added", "changed", "renamed", "removed") if counts[k])
        summary_rows.append(f'<tr><td><a href="#{pid}">{html.escape(p["title"])}</a></td>'
                            f'<td>{html.escape(p["old"][2])}</td><td>{html.escape(p["new"][2])}</td>'
                            f'<td>{summ or "差分なし"}</td></tr>')
        nav_items.append(f'<li><a href="#{pid}">{html.escape(p["title"])}</a></li>')
        articles.append(
            f'<section class="sec dpair" id="{pid}"><h3>{html.escape(p["title"])}</h3>'
            f'<p class="dmeta"><span class="dold">{html.escape(p["old"][2])}</span> → '
            f'<span class="dnew">{html.escape(p["new"][2])}</span>　{summ or "差分なし"}</p>'
            f'<p class="dnote">{p["note"]}</p>'
            f'{"".join(blocks) or "<p>本文の差分はない。</p>"}</section>')
    head = (
        '<header class="chap-head"><div class="crumb">差分</div><h2 id="diffs">版の差分</h2>'
        '<p>要件を要件IDで対応させ、本文の違いを示す。要件IDのない節は見出しで、章の前書きは章の題名で対応させる。'
        'リンクの行き先だけの違いは示さない。要件IDは版ごとに意味を持つ（同じIDでも、版が違えば別の規則である）ため、'
        '「変更」は同じ番号の規則の本文がどう変わったかを示すにすぎない。草案の版は、示した時点の後も変わりうる。</p>'
        '<table class="index"><thead><tr><th>比較</th><th>前</th><th>後</th><th>要約</th></tr></thead>'
        f'<tbody>{"".join(summary_rows)}</tbody></table></header>')
    article = f'<article class="chapter diffs" id="art-diffs">{head}{"".join(articles)}</article>'
    nav = (f'<li class="nav-doc"><details><summary><a href="#diffs">版の差分</a></summary>'
           f'<ul>{"".join(nav_items)}</ul></details></li>')
    return article, nav, badges, search
