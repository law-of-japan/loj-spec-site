"""Read the combinations (組) of versions from the tables of loj-spec's spec/README.md.

The tables are the source: a 組's versions are never written in this repository. Anything the
tables say in a form this module does not know stops the build, so that a page is never made
from a misread row.
"""
import re

COMBOS = "組み合わせて使える版"
REBUILD = "再構築報告の版"
REGISTRY = "登録台帳の版"
REST = "そのほかのすべての組"

# kind -> (column of the table, the page's part key, label), in the order of the chapters
KINDS = {
    "common": ("共通の型", "common", "共通の要件"),
    "loj": ("loj", "loj", "版パッケージ"),
    "loj-history": ("loj-history", "history", "履歴マニフェスト"),
    "loj-glyphs": ("loj-glyphs", "glyphs", "字体注記"),
    "loj-collation": ("loj-collation", "collation", "照合記録"),
    "loj-registry": (None, "registry", "登録台帳"),
    "loj-rebuild": (None, "rebuild", "再構築"),
}
VERSION = r"v\d+(?:(?:alpha|beta)\d+)?"
DRAFT = "（草案）"


class TableError(ValueError):
    """spec/README.md or config.json does not say what the build needs."""


def directory(kind, version, root="spec"):
    """loj/v1alpha2 lives in spec/v1alpha2; every other kind in spec/<kind>/<version>."""
    return f"{root}/{version}" if kind == "loj" else f"{root}/{kind}/{version}"


def table(readme, heading):
    """The first table under a heading -> (header cells, rows of cells)."""
    lines = iter(readme.splitlines())
    if not any(re.fullmatch(rf"#+ {re.escape(heading)}", ln.rstrip()) for ln in lines):
        raise TableError(f"「{heading}」の節がない")
    rows = []
    for ln in lines:
        if ln.startswith("|"):
            rows.append([c.strip().replace("`", "") for c in ln.strip().strip("|").split("|")])
        elif rows or ln.startswith("#"):
            break
    if len(rows) < 3 or any(len(r) != len(rows[0]) for r in rows):
        raise TableError(f"「{heading}」の表を読めない")
    return rows[0], rows[2:]


def match(pattern, cell, where):
    m = re.fullmatch(pattern, cell)
    if not m:
        raise TableError(f"「{where}」の表の「{cell}」を読めない")
    return m


def read(readme):
    """-> {number: {"number", "draft", "versions": {kind: version}, "registries": [version]}} in table order.

    versions holds the columns of the table and the rebuild report's version; a kind the 組 does not use is absent.
    """
    header, rows = table(readme, COMBOS)
    columns = {col: kind for kind, (col, _, _) in KINDS.items() if col}
    if header[0] != "組" or set(header[1:]) != set(columns):
        raise TableError(f"「{COMBOS}」の表の列が、知っている種類と違う: {'、'.join(header)}")
    combos = {}
    for row in rows:
        m = match(rf"(\d+)({DRAFT})?", row[0], COMBOS)
        number = int(m.group(1))
        if number in combos:
            raise TableError(f"「{COMBOS}」の表に組{number}が二度ある")
        versions = {columns[c]: v for c, v in zip(header[1:], row[1:])
                    if match(rf"{VERSION}|なし", v, COMBOS).group(0) != "なし"}
        if not {"common", "loj"} <= set(versions):
            raise TableError(f"「{COMBOS}」の表の組{number}に、共通の型かlojの版がない")
        combos[number] = {"number": number, "draft": bool(m.group(2)), "versions": versions}

    rebuild = {}
    for cell, version in table(readme, REBUILD)[1]:
        v = match(rf"loj-rebuild/({VERSION})(?:{DRAFT})?", version, REBUILD).group(1)
        for n in [REST] if cell == REST else match(r"\d+(?:・\d+)*", cell, REBUILD).group(0).split("・"):
            if n in rebuild:
                raise TableError(f"「{REBUILD}」の表に「{n}」が二度ある")
            rebuild[n] = v
    registry = {}
    for cell, versions in table(readme, REGISTRY)[1]:
        common = match(rf"({VERSION})(?:{DRAFT})?", cell, REGISTRY).group(1)
        if common in registry:
            raise TableError(f"「{REGISTRY}」の表に{common}が二度ある")
        registry[common] = [match(rf"loj-registry/({VERSION})(?:{DRAFT})?", v, REGISTRY).group(1)
                            for v in versions.split("、")]
    for number, c in combos.items():
        v = rebuild.get(str(number), rebuild.get(REST))
        if v is None:
            raise TableError(f"「{REBUILD}」の表に組{number}がない")
        c["versions"]["loj-rebuild"] = v
        if c["versions"]["common"] not in registry:
            raise TableError(f"「{REGISTRY}」の表に共通の型の{c['versions']['common']}がない")
        c["registries"] = registry[c["versions"]["common"]]
    return combos


def resolve(entry, combos, states, without_suite):
    """A config entry (number, slug, tag, registry, ...) -> the entry with its name, parts and draftParts.

    A rebuild report's version that is still a draft becomes a link (draftParts), not a chapter.
    """
    number = entry["number"]
    if number not in combos:
        raise TableError(f"組{number}が「{COMBOS}」の表にない")
    c = combos[number]
    if entry["registry"] not in c["registries"]:
        raise TableError(f"組{number}では、loj-registry/{entry['registry']}を読めない")
    versions = {**c["versions"], "loj-registry": entry["registry"]}
    parts, drafts = [], []
    for kind, (_, key, label) in KINDS.items():
        if kind not in versions:
            continue
        d = directory(kind, versions[kind])
        if kind == "loj-rebuild" and states.get(d) == "草案":
            drafts.append({"dir": d, "label": label})
            continue
        part = {"key": key, "dir": d, "label": label}
        if f"{kind}/{versions[kind]}" not in without_suite:
            part["conformance"] = directory(kind, versions[kind], "conformance")
        parts.append(part)
    return {**entry, "name": f"組{number}", "parts": parts, "draftParts": drafts}


def check_tag(combo, spec):
    """The chapters and the suites a page needs must be in the one tag it is read from."""
    tag = combo["tag"]
    for p in combo["parts"]:
        if not spec.ls_md(tag, p["dir"]):
            raise TableError(f"{combo['name']}: タグ{tag}に{p['dir']}がない。組のすべての版を含むタグを選ぶ")
        manifest = p["dir"].replace("spec/", "conformance/", 1) + "/manifest.json"
        if spec.has_path(tag, manifest) != ("conformance" in p):
            raise TableError(f"{combo['name']}: タグ{tag}の{manifest}の有無が、config.jsonのwithoutSuiteと食い違う")


def differences(combo, other):
    """The kinds whose version differs between two rows of the table -> [(kind, combo's version or None)]."""
    a, b = combo["versions"], other["versions"]
    return [(k, a.get(k)) for k in KINDS if a.get(k) != b.get(k)]


def nearest(combo, paged):
    """The 組 with a page that is closest to this one: the same loj version, then the fewest differences."""
    same = [p for p in paged if p["versions"]["loj"] == combo["versions"]["loj"]]
    return min(same, key=lambda p: len(differences(combo, p)), default=None)
