"""A Box as HTML pages for people (plan 4.4): no network, and a Box is untrusted input.

ro-crate-preview.html reads without JavaScript. index.html beside it is the viewer (box_cli/viewer, its files in
ro-crate-preview_files/), which shows the same Box as Records, Connect and Data (Bas, 2026-11-26). Every piece of text
from the Box passes through esc(); the renderers below only ever add their own tags.
"""
import csv
import importlib.resources
import io
import json
import re
from html import escape as esc

from .box import ISCED, STUBS, catalogue, VIEWER_MARK, VIEWER_PAGE, place as place_of, plain as value_of, reads, types, uid
from .jsonld import file_id, ics_dates, link_url

VIEWER = "ro-crate-preview_files/"
VIEWER_FILES = ("model.js", "viewer.js", "viewer.css")
# The Box's text files go into box.js for the viewer, which cannot read files beside it from file://.
TEXT = ("json", "jsonl", "md", "markdown", "txt", "rtf", "csv", "tsv", "ics", "vcf", "vcard", "webloc")

# Format.md §6: how a built-in relation reads from each end.
SAFE_LINK = re.compile(r"(https?://|mailto:)", re.I)
CSS = """body{font:17px/1.5 Georgia,serif;max-width:46rem;margin:2rem auto;padding:0 1rem;color:#222;background:#fff}
h1,h2,h3,h4,h5,h6,nav,table,.meta{font-family:system-ui,sans-serif}h2{margin-top:3rem;border-bottom:1px solid #ccc}
article{margin:2rem 0;padding-top:.5rem;border-top:1px solid #eee}article:target{background:#fffbe6}
img{max-width:100%;height:auto}table{border-collapse:collapse;font-size:.9rem}td,th{border:1px solid #ccc;padding:.2rem .5rem;text-align:left}
.meta{font-size:.85rem;color:#555}nav a{margin-right:1rem}ul.rel{list-style:none;padding:0}
@media(prefers-color-scheme:dark){body{background:#111;color:#ddd}a{color:#9cf}.meta{color:#aaa}article:target{background:#332}}
@media print{nav{display:none}article{break-inside:avoid}}"""


def safe_link(url, text=None):
    """A link only to http, https or mailto; anything else is shown as text."""
    url = (url or "").strip()
    shown = esc(text if text is not None else url)
    return f'<a href="{esc(url)}" rel="noopener noreferrer">{shown}</a>' if SAFE_LINK.match(url) else shown


def inline(text):
    """Markdown inside a line: code, bold, italic, links. Raw HTML stays text."""
    out = esc(text, quote=False)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<![\w*])[*_]([^*_\n]+)[*_](?![\w*])", r"<em>\1</em>", out)

    def link(m):
        url = m.group(2).replace("&amp;", "&")
        return f'<a href="{esc(url)}" rel="noopener noreferrer">{m.group(1)}</a>' if SAFE_LINK.match(url) else m.group(0)
    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, out)


def markdown(text, level=4):
    """Headings, paragraphs, lists and code blocks; a heading "#" becomes <h{level}>."""
    out, paragraph, listing, code = [], [], None, None

    def flush():
        nonlocal listing
        if paragraph:
            out.append("<p>" + inline(" ".join(paragraph)) + "</p>")
            paragraph.clear()
        if listing:
            out.append(f"</{listing}>")
            listing = None

    for line in text.splitlines():
        if code is not None:
            if line.strip().startswith("```"):
                out.append("<pre><code>" + esc("\n".join(code)) + "</code></pre>")
                code = None
            else:
                code.append(line)
        elif line.strip().startswith("```"):
            flush()
            code = []
        elif m := re.match(r"(#{1,6})\s+(.*)", line):
            flush()
            n = min(6, level + len(m.group(1)) - 1)
            out.append(f"<h{n}>{inline(m.group(2))}</h{n}>")
        elif m := re.match(r"\s*([-*+]|\d+[.)])\s+(.*)", line):
            kind = "ul" if m.group(1) in "-*+" else "ol"
            if listing != kind:
                flush()
                out.append(f"<{kind}>")
                listing = kind
            out.append("<li>" + inline(m.group(2)) + "</li>")
        elif not line.strip():
            flush()
        else:
            if listing:
                flush()
            paragraph.append(line.strip())
    if code is not None:
        out.append("<pre><code>" + esc("\n".join(code)) + "</code></pre>")
    flush()
    return "\n".join(out)


SKIPPED = {"fonttbl", "colortbl", "stylesheet", "info", "pict", "object", "header", "footer", "themedata", "datastore"}


def rtf(source, level=4):
    """The RTF box-maker writes: sizes as headings, bullets, bold, italic. Richer RTF comes out as its text."""
    paragraphs, runs, stack = [], [], []
    state = {"b": False, "i": False, "fs": 24, "skip": False, "uc": 1}
    size, skip_fallback, pos = None, 0, 0

    def text(chars):
        nonlocal size, skip_fallback
        if skip_fallback:
            chars, skip_fallback = chars[skip_fallback:], max(0, skip_fallback - len(chars))
        if chars and not state["skip"]:
            size = size or state["fs"]
            runs.append((chars, state["b"], state["i"]))

    def end():
        nonlocal size
        if any(c.strip() for c, _, _ in runs):
            paragraphs.append((size or 24, list(runs)))
        runs.clear()
        size = None

    token = re.compile(r"\\([a-zA-Z]+)(-?\d+)? ?|\\'([0-9a-fA-F]{2})|\\([^a-zA-Z])|([{}])|[\r\n]+|([^\\{}\r\n]+)")
    while m := token.match(source, pos):
        pos = m.end()
        word, number, hexed, symbol, brace, plain = m.groups()
        if brace == "{":
            stack.append(dict(state))
        elif brace == "}":
            state = stack.pop() if stack else state
        elif word:
            if word in SKIPPED:
                state["skip"] = True
            elif word == "par":
                end()
            elif word in ("b", "i"):
                state[word] = number != "0"
            elif word == "fs" and number:
                state["fs"] = int(number)
            elif word == "uc" and number:
                state["uc"] = int(number)       # how many fallback characters follow each \u: Apple writes \uc0
            elif word == "u" and number:
                text(chr(int(number) % 65536))
                skip_fallback = state["uc"]
            elif word in ("tab", "line"):
                text(" ")
        elif hexed:
            text(bytes.fromhex(hexed).decode("cp1252", "replace"))
        elif symbol == "*":
            state["skip"] = True
        elif symbol in ("\\", "{", "}"):
            text(symbol)
        elif symbol == "~":
            text(" ")
        elif plain:
            text(plain)
    end()

    out, listing = [], False
    for fs, parts in paragraphs:
        body = "".join(f"<strong>{esc(c)}</strong>" if b and fs < 28 else f"<em>{esc(c)}</em>" if i else esc(c)
                       for c, b, i in parts).strip()
        bullet = body.startswith("\u2022")
        if bullet != listing:
            out.append("<ul>" if bullet else "</ul>")
            listing = bullet
        if bullet:
            out.append(f"<li>{body[1:].strip()}</li>")
        elif fs >= 28:
            n = level if fs >= 40 else level + 1
            out.append(f"<h{n}>{body}</h{n}>")
        else:
            out.append(f"<p>{body}</p>")
    if listing:
        out.append("</ul>")
    # An emoji comes as two \u, the halves of one UTF-16 character: joined here; a half alone becomes U+FFFD.
    return "\n".join(out).encode("utf-16", "surrogatepass").decode("utf-16", "replace")


def separator(extension, text):
    """A table's separator, as the app chooses it (CSVTable.detectSeparator): a tab for .tsv, else whichever of comma,
    semicolon and tab its first ten lines have most of, a tie a comma. Excel and Numbers write semicolons where a
    decimal is a comma (Dutch, German, French), and a table may start under a title."""
    if extension == "tsv":
        return "\t"
    first = "\n".join(text.split("\n")[:10])
    return max([",", ";", "\t"], key=first.count)


def plain(text):
    return "\n".join(f"<p>{esc(p.strip())}</p>" for p in re.split(r"\n\s*\n", text) if p.strip())


def body(box, item):
    """The item's own content, by what its file is."""
    path, kind = item["path"], item["meta"]["type"]
    extension = path.rsplit(".", 1)[-1].lower()
    read = lambda: box.read(path).decode("utf-8", "replace")
    if kind in ("image", "sketch") and extension in ("jpg", "jpeg", "png", "gif", "heic", "webp"):
        return f'<p><img src="{esc(file_id(path))}" alt="{esc(item["meta"]["title"])}" loading="lazy"></p>'
    if kind == "link":
        return f"<p>{safe_link(link_url(box, item))}</p>"
    if kind == "event" and extension == "ics":
        start, end = ics_dates(read())
        return f'<p class="meta">{esc(" – ".join(d for d in (start, end) if d))}</p>'
    if extension in ("md", "markdown"):
        return markdown(read())
    if extension == "rtf":
        try:
            return rtf(read())
        except Exception:      # never fail on RTF (plan 4.4)
            return plain(re.sub(r"\\[a-z]+-?\d* ?|[{}]", "", read()))
    if extension == "txt":
        return plain(read())
    if extension in ("csv", "tsv"):
        text = read()
        rows = list(csv.reader(io.StringIO(text), delimiter=separator(extension, text)))
        if not rows:
            return ""
        cells = lambda row, tag: "".join(f"<{tag}>{esc(c)}</{tag}>" for c in row)
        return ("<table><thead><tr>" + cells(rows[0], "th") + "</tr></thead><tbody>"
                + "".join("<tr>" + cells(r, "td") + "</tr>" for r in rows[1:]) + "</tbody></table>")
    return ""


def reading(box, r, backwards):
    """How a relation reads from its from end, or backwards from its to end: the word's label or inverse."""
    row = box.row_of(r)
    if row or r.get("label"):
        label, inverse = (row or r).get("label"), (row or r).get("inverse")
        return (inverse or f"← {label}") if backwards else label
    return reads(r, backwards)


def shown(value, row=None):
    if isinstance(value, list):
        return ", ".join(shown(v, row) for v in value)
    text = {True: "Yes", False: "No"}.get(value, value) if isinstance(value, bool) else value
    return esc(str(text)) + (" " + esc(row["unit"]) if row and row.get("unit") else "")


def export(box):
    items = box.items
    title = lambda i: items[i]["meta"]["title"]
    anchor = lambda i: f'<a href="#{i.lower()}">{esc(title(i))}</a>' if i in items else esc(i)
    by_title = lambda ids: sorted(ids, key=lambda i: (title(i).casefold(), i))
    out_of, into = {}, {}
    for r in box.relations:
        out_of.setdefault(uid(r["from"]), []).append(r)
        if r.get("to"):
            into.setdefault(uid(r["to"]), []).append(r)

    def properties(values):
        if not values:
            return ""
        rows = "".join(f"<tr><th>{esc(name)}</th><td>{shown(value_of(value), box.by_label.get(name))}</td></tr>"
                       for name, value in values.items() if value_of(value) is not None)
        return f"<table>{rows}</table>"

    def relations(i):
        lines = []
        for group, backwards in ((out_of.get(i, []), False), (into.get(i, []), True)):
            for r in group:
                other = uid(r["from"] if backwards else r.get("to") or "")
                line = f"{esc(reading(box, r, backwards))} {anchor(other)}"
                if r.get("note"):
                    line += f" <span class=\"meta\">{esc(r['note'])}</span>"
                if r.get("properties"):
                    line += " <span class=\"meta\">(" + ", ".join(
                        f"{esc(n)}: {shown(value_of(v), box.by_label.get(n))}" for n, v in r["properties"].items() if value_of(v) is not None) + ")</span>"
                lines.append(f"<li>{line}</li>")
        return '<ul class="rel">' + "".join(lines) + "</ul>" if lines else ""

    def article(i):
        item, meta = items[i], items[i]["meta"]
        stars = " " + "★" * meta["stars"] if isinstance(meta.get("stars"), int) and 0 < meta["stars"] <= 5 else ""
        parts = [f'<article id="{i.lower()}"><h3>{esc(meta["title"])}{stars}</h3>']
        kinds = [esc(meta["type"])] + [anchor(c) for c in by_title(set(box.is_a.get(i, [])) & set(items))]
        parts.append(f'<p class="meta">{" · ".join(kinds)}</p>')
        picture = items.get(uid((meta.get("picture") or {}).get("item") or ""))
        if picture and picture["meta"]["type"] == "image":
            parts.append(f'<p><img src="{esc(file_id(picture["path"]))}" alt="{esc(picture["meta"]["title"])}" loading="lazy"></p>')
        if meta.get("note"):
            parts.append(f"<p>{esc(meta['note'])}</p>")
        # The file's own title line would say the heading twice.
        content = body(box, item)
        first = f"<h4>{esc(meta['title'], quote=False)}</h4>"
        parts += [content[len(first):] if content.startswith(first) else content, properties(meta.get("properties")), relations(i)]
        if not item["path"].endswith(STUBS):
            parts.append(f'<p class="meta"><a href="{esc(file_id(item["path"]))}">{esc(item["path"])}</a></p>')
        return "\n".join(p for p in parts if p) + "</article>"

    # The guide: RTF notes whose title starts with a number, in number order; 0 is "Start here" (plan 4.4).
    lesson = lambda i: re.match(r"\d+", title(i))
    notes = [i for i, it in items.items() if it["meta"]["type"] == "note" and it["path"].endswith(".rtf") and lesson(i)]
    guide = sorted(notes, key=lambda i: (int(lesson(i).group()), title(i)))
    tables = by_title(i for i, it in items.items() if it["meta"]["type"] == "data" and i not in guide)
    placed = set(guide) | set(tables)

    groups = []     # (heading, ids): classes, then each class's members, then the rest by type
    if box.classes - placed:
        groups.append(("Classes", by_title(box.classes - placed)))
        placed |= box.classes
    for c in by_title(box.classes):
        members = by_title(i for i in items if i not in placed and c in box.is_a.get(i, []))
        if members:
            groups.append((title(c), members))
            placed |= set(members)
    for kind in sorted({it["meta"]["type"] for i, it in items.items() if i not in placed}):
        groups.append((kind, by_title(i for i, it in items.items() if i not in placed and it["meta"]["type"] == kind)))

    def tree(c, seen):
        kids = by_title(k for k, parents in box.kind_of.items() if c in parents and k in items and k not in seen)
        return f"<li>{anchor(c)}" + ("<ul>" + "".join(tree(k, seen | {k}) for k in kids) + "</ul>" if kids else "") + "</li>"
    roots = by_title(c for c in box.classes if not set(box.kind_of.get(c, [])) & box.classes)
    words = [r for r in box.rows.values() if "value" not in r and not r.get("hidden")]
    props = [r for r in box.rows.values() if "value" in r and not r.get("hidden")]
    end = lambda row, key: anchor(uid(row[key])) if row.get(key) and uid(row[key]) in items else \
        esc(box.rows.get(uid(row.get(key) or ""), {}).get("label", ""))
    cell_rows = lambda rows, cells: "".join("<tr>" + "".join(f"<td>{c}</td>" for c in cells(r)) + "</tr>" for r in rows)

    when = []
    for i, it in items.items():
        if it["meta"]["type"] == "event" and it["path"].endswith(".ics"):
            start = ics_dates(box.read(it["path"]).decode("utf-8", "replace"))[0]
            if start:
                when.append((start, i))
        elif it["meta"].get("dateChosen") and it["meta"].get("created"):
            when.append((str(it["meta"]["created"]), i))
    places = by_title(i for i, it in items.items() if {"lat", "lng"} <= set(place_of(it["meta"])))

    def place_line(i):
        place = place_of(items[i]["meta"])
        lat, lng = float(place["lat"]), float(place["lng"])
        url = f"https://www.openstreetmap.org/?mlat={lat}&mlon={lng}#map=12/{lat}/{lng}"
        return f"<li>{anchor(i)} <span class=\"meta\">{lat}, {lng} · {safe_link(url, 'map')}</span></li>"

    memory = box.memory
    name = memory.get("name") or box.root_name
    sections = [("guide", "Guide", "".join(article(i) for i in guide)),
                ("model", "Model", "".join([
                    "<h3>Classes</h3><ul>" + "".join(tree(c, {c}) for c in roots) + "</ul>" if roots else "",
                    "<h3>Relation words</h3><table><tr><th></th><th>Word</th><th>Read backwards</th><th>From</th><th>To</th></tr>"
                    + cell_rows(words, lambda r: [esc(r.get("emoji", "")), esc(r.get("label", "")), esc(r.get("inverse", "")),
                                                  end(r, "domain"), end(r, "range")]) + "</table>" if words else "",
                    "<h3>Properties</h3><table><tr><th>Property</th><th>Of</th><th>Type</th><th>Unit</th><th>Required</th></tr>"
                    + cell_rows(props, lambda r: [esc(r.get("label", "")), end(r, "domain"), esc(str(r.get("value", ""))),
                                                  esc(r.get("unit", "")), "Yes" if r.get("required") else ""]) + "</table>" if props else ""])),
                ("items", "Items", "".join(f"<h3>{esc(h)}</h3>" + "".join(article(i) for i in ids) for h, ids in groups)),
                ("tables", "Tables", "".join(article(i) for i in tables)),
                ("timeline", "Timeline", "<ul>" + "".join(f"<li>{esc(d)} {anchor(i)}</li>" for d, i in sorted(when)) + "</ul>" if when else ""),
                ("places", "Places", "<ul>" + "".join(place_line(i) for i in places) + "</ul>" if places else "")]
    sections = [s for s in sections if s[2]]
    facts = [f"by {esc(memory['madeBy'])}" if memory.get("madeBy") else "", esc(str(memory.get("exportedAt", ""))),
             f"{len(items)} items", f"{len(box.relations)} relations", f"{len(words)} words", f"{len(props)} properties"]
    # What a catalogue asks (Format.md §10), under the facts: the summary in the Box's language, then a line of the rest.
    said = catalogue(memory)
    lang = f' lang="{esc(said["language"])}"' if "language" in said else ""
    about = [esc(said["kind"].capitalize()) if "kind" in said else "",
             f"in {esc(said['language'])}" if "language" in said else "",
             ", ".join(f"ISCED {n} {esc(ISCED[n])}" for n in said.get("level", [])),
             f"for {esc(said['audience'])}" if "audience" in said else "",
             "about " + ", ".join(safe_link(s["iri"], s["name"]) if "iri" in s else esc(s["name"]) for s in said["subjects"])
             if "subjects" in said else ""]
    summary = (f'<p class="summary"{lang}>{esc(said["summary"])}</p>' if "summary" in said else "") + \
        (f'<p class="meta">{" · ".join(a for a in about if a)}</p>' if any(about) else "")
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file: data:; style-src 'unsafe-inline'">
<title>{esc(name)}</title>
<style>{CSS}</style>
</head>
<body>
<header><h1>{esc(name)}</h1><p class="meta">{" · ".join(f for f in facts if f)}</p>{summary}
<nav>{"".join(f'<a href="#{k}">{h}</a>' for k, h, _ in sections)}</nav></header>
<main>
{"".join(f'<section id="{k}"><h2>{h}</h2>{content}</section>' + chr(10) for k, h, content in sections)}</main>
</body>
</html>
"""
    return page.encode("utf-8")


def index_page(box):
    """The viewer as the Box's index.html: a double-click in the unpacked Box opens it, with its data from box.js."""
    name = esc(box.memory.get("name") or box.root_name)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{VIEWER_MARK}
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self' file:; style-src 'self' file:; img-src 'self' file: blob: data:">
<title>{name}</title>
<link rel="stylesheet" href="{VIEWER}viewer.css">
</head>
<body>
<noscript><p>The Box viewer needs JavaScript. Without it, open <a href="ro-crate-preview.html">ro-crate-preview.html</a>.</p></noscript>
<script src="{VIEWER}box.js"></script>
<script src="{VIEWER}model.js"></script>
<script src="{VIEWER}viewer.js"></script>
</body>
</html>
""".encode("utf-8")


def viewer_files(box):
    """The viewer: index.html, and the Box's data and the viewer's files under ro-crate-preview_files/. None when the
    Box has an index.html of its own, which is the Box's, not ours to replace."""
    if VIEWER_PAGE in box.names and not box.is_viewer(VIEWER_PAGE):
        return {}
    names = [n for n in box.names if not n.startswith(VIEWER) and not box.is_viewer(n)
             and n.rsplit("/", 1)[-1] not in ("ro-crate-metadata.json", "ro-crate-preview.html")]
    text = {}
    for name in names:
        if name.rsplit(".", 1)[-1].lower() in TEXT:
            try:
                text[name] = box.read(name).decode("utf-8")
            except UnicodeDecodeError:
                pass        # a binary plist .webloc: the viewer does without it
    data = {"name": box.memory.get("name") or box.root_name, "names": names, "text": text}
    made = {VIEWER_PAGE: index_page(box),
            VIEWER + "box.js": ("window.SOUV_BOX = " + json.dumps(data, ensure_ascii=False, sort_keys=True) + ";\n").encode("utf-8")}
    viewer = importlib.resources.files("box_cli") / "viewer"
    made.update({VIEWER + name: (viewer / name).read_bytes() for name in VIEWER_FILES})
    return made
