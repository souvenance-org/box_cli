"""box-cli: read, check, compare, export, unpack and pack a Souvenance Box. Exit 0 fine, 1 findings, 2 usage, 3 the Box cannot be read."""
import argparse
import collections
import importlib.resources
import json
import os
import re
import sys
import textwrap
import time
import zipfile
from urllib.parse import quote

from . import __version__, cypher, diff, html, jsonld, mcp, record, site, sqlite, validate
from .ask import chain
from .box import EXPORT, ISCED, Box, BoxError, boxes, catalogue, entry_name, limits, uid

IMAGES = (".jpg", ".jpeg", ".png", ".heic", ".gif", ".webp")
WIDTH = 80      # plain output fits 80 columns (UC4); --json is never shortened


def fit(text):
    return text if len(text) <= WIDTH else text[:WIDTH - 1] + "…"


def info(args):
    box = Box(args.box)
    words = sum("value" not in r for r in box.rows.values())
    data = {"name": box.memory.get("name"), "id": box.memory.get("id"), "madeBy": box.memory.get("madeBy"),
            "license": box.memory.get("license"), "exportedAt": box.memory.get("exportedAt"),
            "catalogue": catalogue(box.memory), "formatVersion": box.format_version(),
            "items": dict(sorted(collections.Counter(i["meta"]["type"] for i in box.items.values()).items())),
            "relations": len(box.relations), "words": words, "properties": len(box.rows) - words,
            "export": box.export_state()}
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        # What the counts count, so info, the MCP model and the viewer can be told apart (#15).
        classed = sum(r.get("type") in ("instance_of", "subclass_of") for r in box.relations)
        if classed:
            data["relations"] = f'{data["relations"]}, of which {classed} say what kind an item is (is a, is a kind of)'
        data["words"] = f'{data["words"]} of the Box\'s own, besides the built-in ones'
        said = data.pop("catalogue")
        for key, value in said.items():
            # What a catalogue asks, a line each: subjects by name, levels as their numbers.
            data[key] = ", ".join(s["name"] for s in value) if key == "subjects" \
                else ", ".join(f"{n} {ISCED[n]}" for n in value) if key == "level" else value
        for key, value in data.items():
            if isinstance(value, dict):
                value = ", ".join(f"{n} {k}" for k, n in value.items())
            if value is not None:
                # Wrapped, not cut: a summary shows all it has.
                print(textwrap.fill(str(value), WIDTH, initial_indent=f"{key + ':':15}", subsequent_indent=" " * 15))
    return 0


def item(box, name):
    """The one item named by its id, a unique id prefix, or its exact title, in any case (plan 4.1)."""
    if uid(name) in box.items:
        return uid(name)
    found = sorted(i for i, it in box.items.items()
                   if i.startswith(uid(name)) or it["meta"]["title"].casefold() == name.casefold())
    if len(found) != 1:
        raise LookupError(f'"{name}" names {"no item" if not found else "several items"}'
                          + "".join(f'\n  {i}  {box.items[i]["meta"]["title"]}' for i in found))
    return found[0]


def ls(args):
    box = Box(args.box)
    kind = args.cls and item(box, args.cls)
    rows = [{"id": i["id"], "type": i["meta"]["type"], "title": i["meta"]["title"],
             "classes": sorted(box.items[c]["meta"]["title"] for c in box.is_a.get(i["id"], []) if c in box.items)}
            for i in sorted(box.items.values(), key=lambda i: i["meta"]["title"].casefold())
            if args.type in (None, i["meta"]["type"]) and (not kind or kind in box.classes_of(i["id"]))]
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        for r in rows:
            print(fit(f'{r["id"][:8]}  {r["type"]:8} {r["title"]}' + (f'  ({", ".join(r["classes"])})' if r["classes"] else "")))
    return 0


def show(args):
    box = Box(args.box)
    i = item(box, args.item)
    meta, title = box.items[i]["meta"], lambda j: box.items[j]["meta"]["title"] if j in box.items else j
    relations = []
    for r in box.relations:
        ends = uid(r["from"]), uid(r.get("to") or "")     # a reaction has no to
        for backwards in (False, True):
            if ends[backwards] == i:
                other = ends[not backwards] or None
                relations.append({"id": r["id"], "reads": html.reading(box, r, backwards), "other": other,
                                  "title": other and title(other), "note": r.get("note"),
                                  "properties": r.get("properties")})
    data = {"id": i, "type": meta["type"], "title": meta["title"], "path": box.items[i]["path"],
            "classes": sorted(title(c) for c in box.is_a.get(i, [])),
            "fields": {k: v for k, v in meta.items() if k not in ("id", "type", "title", "properties")},
            "properties": {n: {"value": v, "unit": (box.by_label.get(n) or {}).get("unit")}
                           for n, v in (meta.get("properties") or {}).items()},
            "relations": relations}
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    line = lambda key, value: print(fit(f"{key + ':':{max(12, len(key) + 2)}}{value}"))
    unit = lambda name, value: f"{value} {box.by_label[name]['unit']}" if box.by_label.get(name, {}).get("unit") else value
    print(fit(data["title"]))
    for key in ("id", "type", "path"):
        line(key, data[key])
    if data["classes"]:
        line("is a", ", ".join(data["classes"]))
    # What the item says first, then the app's bookkeeping; relations by how they read, so a word's ends stand together (#16).
    for name, p in data["properties"].items():
        line(name, unit(name, p["value"]))
    for key, value in data["fields"].items():
        line(key, value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))
    for r in sorted(relations, key=lambda r: (r["reads"].casefold(), (r["title"] or "").casefold())):
        extra = "".join(f"; {n}: {unit(n, v)}" for n, v in (r["properties"] or {}).items())
        print(fit(f'  {r["reads"]} {r["title"] or ""}' + (f'  ({r["note"]}{extra})' if r["note"] else f"  ({extra[2:]})" if extra else "")))
    return 0


def path(args):
    box = Box(args.box)
    start, goal = item(box, args.a), item(box, args.b)
    title = lambda i: box.items[i]["meta"]["title"]
    found = chain(box, start, goal, args.classes)
    if found is None:
        print(fit(f'box-cli: no path from {title(start)} to {title(goal)}'
                  + ("" if args.classes else ', not counting "is a" (try --classes)')), file=sys.stderr)
        return 1
    steps = [{"relation": r["id"], "reads": html.reading(box, r, backwards), "id": there, "title": title(there)}
              for r, backwards, there in found]
    if args.json:
        print(json.dumps({"from": {"id": start, "title": title(start)}, "to": {"id": goal, "title": title(goal)},
                          "steps": steps}, ensure_ascii=False, indent=2))
    else:
        print(fit(title(start)))
        for step in steps:
            print(fit(f'  {step["reads"]} {step["title"]}'))
    return 0


def compare(args):
    found = diff.changes(Box(args.a), Box(args.b))
    if args.json:
        print(json.dumps(found, ensure_ascii=False, indent=2))
        return 1 if found else 0
    shown = lambda v: "–" if v is None else v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    short = lambda v: shown(v) if len(shown(v)) <= 24 else shown(v)[:23] + "…"
    for c in found:
        detail = "; ".join(f"{k} {short(v[0])} → {short(v[1])}" for k, v in c["fields"].items())
        print(fit(f'{c["change"]:8} {c["kind"]:9}{c["title"]}' + (f": {detail}" if detail else "")))
    if not found:
        print("identical")
    return 1 if found else 0


def check(args):
    failed, report = False, []
    for path in args.box:
        try:
            found = validate.findings(Box(path))
        except BoxError as error:
            found = [("E01", "", str(error))]
        for rule, where, message in found:
            report.append({"box": path, "rule": rule, "where": where, "message": message})
            if not args.json:
                print(f"{path}: {rule} {where}: {message}", file=sys.stderr)
        failed = failed or any(rule.startswith("E") or args.strict for rule, _, _ in found)
        if not args.json:
            # The outcome on standard output, so a person sees it without the exit code (#16).
            errors = sum(rule.startswith("E") for rule, _, _ in found)
            warnings = len(found) - errors
            print(f"{path}: " + (f"{errors} error{'s' * (errors != 1)}, {warnings} warning{'s' * (warnings != 1)}" if found else "ok"))
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if failed else 0


def catalogue_record(args):
    """What a repository's catalogue asks of the Box, each field with where in the Box it came from (record.py)."""
    box = Box(args.box)
    doi = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", args.doi.strip(), flags=re.I) if args.doi else None
    if doi and not re.fullmatch(record.DOI, doi):
        raise LookupError(f'"{args.doi}" is not a DOI, such as 10.5072/zenodo.653034')
    if args.form:
        made = record.FORMS[args.form](box, doi)
        if made is None:
            raise LookupError("this record names the day the Box was sent: pack the Box first (box-cli pack)")
        sys.stdout.write(made.decode("utf-8"))
        return 0
    found = record.fields(box, doi)
    if args.json:
        print(json.dumps(found, ensure_ascii=False, indent=2))
        return 0

    def words(value):
        """A value on one line: a list by its members, a member by its name and what names it elsewhere."""
        if isinstance(value, list):
            return "; ".join(words(v) for v in value)
        if isinstance(value, dict):
            first = str(value.get("name") or value.get("title") or "")
            if "code" in value:
                first = f'{value["code"]} {first}'
            rest = [str(value[k]) for k in ("orcid", "affiliation", "ror", "iri", "url", "spdx") if value.get(k)]
            return first + (f' ({", ".join(rest)})' if rest else "")
        return str(value)

    for f in found:
        # Wrapped, not cut: a record is read whole. Only an address longer than the line is cut.
        wrap = lambda text, lead: print("\n".join(fit(line) for line in textwrap.wrap(
            text, WIDTH, initial_indent=lead, subsequent_indent=" " * 13, break_long_words=False, break_on_hyphens=False)))
        if f["field"] == "references" and f["value"]:
            print(f'{"references:":13}{len(f["value"])}, {f["from"]}')
            for ref in f["value"]:
                print(fit(f'{"":13}{ref["url"]}'))
        elif f["value"] is None:
            wrap(f'not said ({f["from"]})', f'{f["field"] + ":":13}')
        else:
            wrap(words(f["value"]), f'{f["field"] + ":":13}')
            wrap(f'({f["from"]})', " " * 13)
    return 0


def warn_heic(box):
    """HEIC, the iPhone's photo format, shows in Safari only: elsewhere the preview has an empty frame."""
    heic = [n for n in box.content if n.lower().endswith((".heic", ".heif"))]
    if heic:
        print(f"box-cli: warning: {len(heic)} HEIC image{'s' * (len(heic) > 1)} in the preview show only in Safari: "
              + ", ".join(heic), file=sys.stderr)


def exported(box):
    """Every file the export puts in a Box: the JSON-LD, the page, and the viewer the page loads."""
    return {EXPORT[0]: jsonld.export(box), EXPORT[1]: html.export(box), **html.viewer_files(box)}


def entry_for(name, when):
    """A zip entry everyone can read once unpacked (rw-r--r--): a hand-made ZipInfo is owner-only, which a web server
    serving the unpacked Box cannot read."""
    info = zipfile.ZipInfo(name, when)
    info.external_attr = 0o644 << 16
    return info


def derived(box, name):
    """A file the export makes, and replaces as a whole: never part of the Box itself."""
    return name in EXPORT or name.startswith(html.VIEWER) or box.is_viewer(name)


def export(args):
    # Into the Box itself only when it is one: a Box without its id and name gets no crate that says otherwise (#19).
    box = sendable(args.box) if args.in_place else Box(args.box)
    if args.stdout != "jsonld":
        warn_heic(box)
    if args.stdout:
        sys.stdout.buffer.write({"jsonld": jsonld.export, "html": html.export, "cypher": cypher.export, "sql": sqlite.script,
                                 "sqlite": sqlite.export}[args.stdout](box))
        return 0
    made = exported(box)
    if args.in_place and os.path.isfile(args.box):
        # A new zip beside the old one, renamed over it only when complete; entries keep their order and compression.
        partial = args.box + ".partial"
        try:
            with zipfile.ZipFile(args.box) as old, zipfile.ZipFile(partial, "w") as new:
                for entry in old.infolist():
                    if not (entry_name(entry).startswith(box.prefix) and derived(box, entry_name(entry)[len(box.prefix):])):
                        new.writestr(entry, old.read(entry))
                for name, data in made.items():
                    # A fixed date, so exporting twice gives the same file.
                    new.writestr(entry_for(box.prefix + name, (1980, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
        except BaseException:
            # The Box stays as it was, and nothing half-written is left beside it (as pack).
            if os.path.exists(partial):
                os.remove(partial)
            raise
        os.replace(partial, args.box)
    else:
        folder = args.box if args.in_place else args.out
        os.makedirs(folder, exist_ok=True)
        for name, data in made.items():
            os.makedirs(os.path.join(folder, os.path.dirname(name)), exist_ok=True)
            with open(os.path.join(folder, name), "wb") as f:
                f.write(data)
    return 0


def unpack(args):
    if not os.path.isfile(args.box):
        raise BoxError(f"{args.box}: not a .mem")
    box = Box(args.box)
    target = os.path.join(args.dir, box.root_name)
    os.makedirs(target)       # never writes into a folder that is already there
    for name in box.names:
        path = os.path.join(target, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(box.read(name))
        os.utime(path, (box.modified(name),) * 2)
    print(target)
    return 0


class NotSendable(BoxError):
    """A Box that reads, but is no Box to send: without its memory.json, or its id and name."""


def sendable(given, folders=False):
    """The Box at a path, when it is one to send or export into (pack, ro-crate, web, catalogue, export --in-place): it has a memory.json with its id and
    name (E01). Otherwise BoxError, before anything is written (#17, #19)."""
    box = Box(given)
    if "memory.json" not in box.names:
        # unpack makes the Box folder inside the folder it is given: sending that one gave a Box without a name.
        inside = [p for p in boxes(given) if p != given and (os.path.isdir(p) or not folders)] if os.path.isdir(given) else []
        noun = "Box folder" if folders else "Box"
        hint = f"; the {noun} is {inside[0]}" if len(inside) == 1 else \
               f"; the {noun}s in it are {', '.join(inside)}" if inside else ""
        raise NotSendable(f"{given}: no memory.json, so not a {'Box folder' if os.path.isdir(given) else 'Box'}{hint}")
    for rule, where, message in box.findings:
        if rule == "E01":       # a Box without its name and id is no Box to send
            raise NotSendable(f"{given}: {where}: {message}; box-cli validate tells what else")
    return box


def pack(args):
    if not os.path.isdir(args.box):
        raise BoxError(f"{args.box}: not a Box folder")
    box = sendable(args.box, folders=True)
    made = {} if args.no_export else exported(box)
    if made:
        warn_heic(box)
    return write_zip(box, args.out or os.path.normpath(args.box) + ".mem", box.root_name + "/", made)


def crate(args):
    """A Box as an archive expects an RO-Crate: a zip with ro-crate-metadata.json at its root, not one folder down."""
    box = sendable(args.box)
    warn_heic(box)
    out = args.out or (os.path.splitext(args.box)[0] if os.path.isfile(args.box) else os.path.normpath(args.box)) + ".zip"
    return write_zip(box, out, "", exported(box))


def web(args):
    """A Box as a folder to put on a web server at its address: its files, a fresh export, and the .mem to take away."""
    box = sendable(args.box)
    given = args.address or box.memory.get("address")
    address = jsonld.address_of(given)
    if not address:
        raise LookupError(f"not a web address: {given}" if given else "the Box has no web address: give --address")
    # Never into what is there: a file taken out of the Box would stay online.
    if os.path.exists(args.dir) and (not os.path.isdir(args.dir) or os.listdir(args.dir)):
        raise LookupError(f"{args.dir}: not an empty folder")
    publish(box, args.dir, address)
    email = " and the sender's email address" if box.memory.get("email") else ""
    print(f"box-cli: everything in {args.dir}{email} is public once uploaded to {address}", file=sys.stderr)
    return 0


def publish(box, folder, address):
    """A Box into an empty folder at its web address: its files, a fresh export, the .mem, its catalogue records, and
    a page that says to readers, reference managers and harvesters what it is (site.signposting, Librarians.md 6)."""
    if box.memory.get("address") != address:
        box.memory["address"] = address       # travels with the Box, so whoever receives it names its things the same
        box.changed["memory.json"] = (json.dumps(box.memory, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    warn_heic(box)
    made = exported(box)
    os.makedirs(folder, exist_ok=True)
    mem = box.root_name + ".mem"
    write_zip(box, os.path.join(folder, mem), box.root_name + "/", made)       # first: it checks the limits
    described = site.records(box)
    if "index.html" in made:
        # Where a program that follows a name finds the data, and how a reader cites it.
        links = (f'<link rel="alternate" type="application/ld+json" href="{EXPORT[0]}">\n'
                 f'<link rel="alternate" type="application/zip" href="{quote(mem)}">\n'
                 + site.signposting(box, address, quote(mem), described) + "</head>")
        made["index.html"] = made["index.html"].replace(b"</head>", links.encode("utf-8"), 1)
        made["index.html"] = made["index.html"].replace(b"</body>", (site.cite_footer(box, address) + "</body>").encode("utf-8"), 1)
    else:
        print("box-cli: warning: the Box has an index.html of its own: a name opens that page, not the viewer", file=sys.stderr)
    files = {name: box.read(name) for name in box.names if not derived(box, name)}
    # A record is the Box's own file when it has one of that name: the Box wins, as with index.html.
    for name, data in {**{n: d for n, d in described.items() if n not in files}, **files, **made}.items():
        path = os.path.join(folder, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)


def catalogue_site(args):
    """A folder of Boxes as a catalogue to put on a web server, without a backend (Librarians.md, piece 8): each Box
    in a folder of its own at its address, a page that lists and searches them, a sitemap, and with --email an OAI-PMH
    static repository."""
    address = jsonld.address_of(args.address)
    if not address:
        raise LookupError(f"not a web address: {args.address}")
    if os.path.exists(args.dir) and (not os.path.isdir(args.dir) or os.listdir(args.dir)):
        raise LookupError(f"{args.dir}: not an empty folder")
    taken, entries, published = set(), [], []
    for path in boxes(args.boxes):
        try:
            box = sendable(path)
        except NotSendable as error:
            print(f"box-cli: {error} (left out)", file=sys.stderr)
            continue
        name = site.slug(box.memory.get("name") or box.root_name, taken)
        publish(box, os.path.join(args.dir, name), address + name + "/")
        box.memory["address"] = address + name + "/"
        entries.append(site.summary(box, name))
        published.append((box, name))
    if not entries:
        raise LookupError(f"{args.boxes}: no Box to publish")
    title = args.name or "Boxes"
    made = {"index.html": site.index(entries, title, address), "catalogue.js": site.SCRIPT, "catalogue.css": site.STYLE,
            "sitemap.xml": site.sitemap(address, [e["slug"] for e in entries]),
            "catalogue.json": (json.dumps(entries, ensure_ascii=False, indent=2) + "\n").encode("utf-8")}
    if args.email:
        made["oai.xml"] = site.oai_static(published, title, address, args.email, args.gateway)
    for name, data in made.items():
        with open(os.path.join(args.dir, name), "wb") as f:
            f.write(data)
    print(f"box-cli: {len(entries)} Boxes in {args.dir}, public once uploaded to {address}"
          + ("" if args.email else "; with --email, also an OAI-PMH static repository (oai.xml)"), file=sys.stderr)
    return 0


def write_zip(box, out, prefix, made):
    partial = out + ".partial"
    try:
        with zipfile.ZipFile(partial, "w") as z:
            for name in box.names:
                if not (made and derived(box, name)):
                    when = max(time.localtime(box.modified(name))[:6], (1980, 1, 1, 0, 0, 0))
                    # As build_box.py: an image does not deflate, stored it unpacks without inflating.
                    method = zipfile.ZIP_STORED if name.lower().endswith(IMAGES) else zipfile.ZIP_DEFLATED
                    z.writestr(entry_for(prefix + name, when), box.read(name), method)
            for name, data in made.items():
                z.writestr(entry_for(prefix + name, (1980, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(partial) as z:
            limits(partial, z.infolist())     # what is sent can be opened (Format.md §10)
    except BaseException:
        if os.path.exists(partial):
            os.remove(partial)
        raise
    os.replace(partial, out)
    print(out)
    return 0


def viewer(args):
    """The standalone viewer: a page that opens any Box dropped on it, for a website or a folder of one's own."""
    os.makedirs(args.dir, exist_ok=True)
    files = importlib.resources.files("box_cli") / "viewer"
    # And the librarian's desk beside it (desk.html): a catalogue record from a dropped Box.
    for name in ("index.html",) + html.VIEWER_FILES + ("desk.html", "desk.css", "desk.js", "record.js"):
        with open(os.path.join(args.dir, name), "wb") as f:
            f.write((files / name).read_bytes())
    print(os.path.join(args.dir, "index.html"))
    return 0


def serve(args):
    """An MCP server over the Boxes at a path, until standard input ends."""
    return mcp.serve(args.boxes)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="box-cli", description="Read, check and export a Souvenance Box (.mem or folder).")
    parser.add_argument("--version", action="version", version=f"box-cli {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("info", help="what a Box holds, and whether its export is current")
    p.add_argument("box"), p.add_argument("--json", action="store_true"), p.set_defaults(run=info)
    p = commands.add_parser("ls", help="one line per item")
    p.add_argument("box"), p.add_argument("--type"), p.add_argument("--class", dest="cls", metavar="CLASS")
    p.add_argument("--json", action="store_true"), p.set_defaults(run=ls)
    p = commands.add_parser("show", help="an item's fields, properties and relations")
    p.add_argument("box"), p.add_argument("item", help="its id, a unique id prefix, or its title")
    p.add_argument("--json", action="store_true"), p.set_defaults(run=show)
    p = commands.add_parser("path", help="the shortest chain of relations between two items")
    p.add_argument("box"), p.add_argument("a"), p.add_argument("b")
    p.add_argument("--classes", action="store_true", help='also through "is a" and "is a kind of"')
    p.add_argument("--json", action="store_true"), p.set_defaults(run=path)
    p = commands.add_parser("diff", help="what changed between two Boxes; exit 1 when they differ")
    p.add_argument("a"), p.add_argument("b"), p.add_argument("--json", action="store_true"), p.set_defaults(run=compare)
    p = commands.add_parser("validate", help="check Boxes; findings on stderr, a line a Box on stdout, exit 1 on errors")
    p.add_argument("box", nargs="+"), p.add_argument("--strict", action="store_true", help="warnings fail too")
    p.add_argument("--json", action="store_true"), p.set_defaults(run=check)
    p = commands.add_parser("export", help="write ro-crate-metadata.json and ro-crate-preview.html")
    p.add_argument("box"), p.set_defaults(run=export)
    target = p.add_mutually_exclusive_group(required=True)
    target.add_argument("--in-place", action="store_true", help="into the Box itself")
    target.add_argument("-o", "--out", metavar="DIR")
    target.add_argument("--stdout", choices=["jsonld", "html", "cypher", "sql", "sqlite"],
                        help="one of the exports to standard output: cypher is the Box for Neo4j, sqlite a database "
                             "(redirect it to a file), sql the same as SQL")
    p = commands.add_parser("record", help="what a repository's catalogue asks of the Box, each field with where in "
                                           "the Box it came from; or that record as a file")
    p.add_argument("box"), p.add_argument("--doi", help="the DOI the repository gave or reserved")
    p.add_argument("--as", dest="form", choices=sorted(record.FORMS),
                   help="the record itself to standard output: datacite is DataCite XML, dc Dublin Core as OAI-PMH gives "
                        "it, lom IEEE LOM for learning material, inveniordm the draft Zenodo and other InvenioRDM "
                        "repositories take")
    p.add_argument("--json", action="store_true"), p.set_defaults(run=catalogue_record)
    p = commands.add_parser("viewer", help="write the standalone Box viewer (index.html) and the librarian's desk (desk.html) into DIR")
    p.add_argument("dir"), p.set_defaults(run=viewer)
    p = commands.add_parser("unpack", help="extract the Box folder of a .mem into DIR, as DIR/<Box name>; prints that folder")
    p.add_argument("box"), p.add_argument("dir"), p.set_defaults(run=unpack)
    p = commands.add_parser("pack", help="zip a Box folder (the one unpack prints) as a .mem, with a fresh export")
    p.add_argument("box"), p.add_argument("-o", "--out", metavar="OUT.mem")
    p.add_argument("--no-export", action="store_true", help="leave the export as it is in the folder")
    p.set_defaults(run=pack)
    p = commands.add_parser("ro-crate", help="zip a Box as an RO-Crate for an archive (Zenodo): the crate at the "
                                             "zip's root, with a fresh export")
    p.add_argument("box"), p.add_argument("-o", "--out", metavar="OUT.zip"), p.set_defaults(run=crate)
    p = commands.add_parser("web", help="write a folder to put on a web server: the Box, its things named at its "
                                        "address, a viewer and the .mem")
    p.add_argument("box"), p.add_argument("dir", help="a new or empty folder")
    p.add_argument("--address", metavar="URL", help="where the folder will be, e.g. https://example.org/boxes/apollo/; "
                                                    "without it the Box's own")
    p.set_defaults(run=web)
    p = commands.add_parser("catalogue", help="write a folder of Boxes as a catalogue to put on a web server: each Box "
                                              "at its address, a page that searches them, a sitemap and an OAI-PMH "
                                              "static repository")
    p.add_argument("boxes", metavar="boxes-dir"), p.add_argument("dir", help="a new or empty folder")
    p.add_argument("--address", metavar="URL", required=True, help="where the folder will be, e.g. https://example.org/boxes/")
    p.add_argument("--name", help="the catalogue's name, e.g. the library's")
    p.add_argument("--email", help="whom a harvester writes to; with it, oai.xml")
    p.add_argument("--gateway", metavar="URL", help="the OAI-PMH static repository gateway the library uses")
    p.set_defaults(run=catalogue_site)
    p = commands.add_parser("mcp", help="an MCP server on standard input and output over a .mem, a Box folder or a "
                                        "folder of them: Claude looks up in the Boxes (model, members, ranking, "
                                        "value, related, search, show, path)")
    p.add_argument("boxes", metavar="boxes-dir"), p.set_defaults(run=serve)
    try:
        try:
            args = parser.parse_args(argv)
        except SystemExit as done:
            if done.code == 0:          # argparse exits after printing --help or --version
                sys.stdout.flush()
            raise
        code = args.run(args)
        # A short output can still sit in the block buffer here. Flushing inside the try sends a
        # reader that has gone into the BrokenPipeError clause below, instead of raising at exit.
        sys.stdout.flush()
        return code
    except LookupError as error:
        print(f"box-cli: {error.args[0]}", file=sys.stderr)
        return 2
    except BoxError as error:
        print(f"box-cli: {error}", file=sys.stderr)
        return 3
    except BrokenPipeError:
        # The reader closed the pipe (`head`, `less`, `grep -m1`): a Unix tool ends quietly there, so no message and
        # exit 0. Standard output is pointed at /dev/null, or the interpreter's last flush raises again at exit.
        silent = os.open(os.devnull, os.O_WRONLY)
        os.dup2(silent, sys.stdout.fileno())
        os.close(silent)
        return 0
    except (OSError, zipfile.BadZipFile) as error:
        print(f"box-cli: {error}", file=sys.stderr)
        return 3
