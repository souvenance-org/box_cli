"""A Box as a SQLite database, for SQL tools (Souvenance Design/GraphExport.md): DB Browser, pandas, R, Datasette.
`script(box)` is the database as SQL, one statement a line, pure and deterministic, which the app's port must give
byte for byte; `export(box)` runs it into a database file. The file itself is not compared: SQLite writes its own
version into the header."""
import json
import os
import sqlite3
import tempfile

from . import classify
from .box import catalogue, place as place_of, plain, reads, several, types, uid
from .jsonld import ics_dates, urn

TABLES = """CREATE TABLE box (id TEXT PRIMARY KEY, name TEXT, license TEXT, summary TEXT, language TEXT, audience TEXT, kind TEXT, level TEXT);
CREATE TABLE subjects (name TEXT NOT NULL, iri TEXT);
CREATE TABLE items (id TEXT PRIMARY KEY, title TEXT NOT NULL, type TEXT NOT NULL, created TEXT, modified TEXT, note TEXT, url TEXT, latitude REAL, longitude REAL, start TEXT, "end" TEXT, iri TEXT);
CREATE TABLE tags (item TEXT NOT NULL REFERENCES items(id), tag TEXT NOT NULL);
CREATE TABLE classes (item TEXT NOT NULL REFERENCES items(id), class TEXT NOT NULL REFERENCES items(id));
CREATE TABLE words (id TEXT PRIMARY KEY, label TEXT, kind TEXT NOT NULL, value TEXT, inverse TEXT, emoji TEXT, domain TEXT REFERENCES items(id), range TEXT REFERENCES items(id), unit TEXT, required INTEGER, preset TEXT, many INTEGER, iri TEXT, choices TEXT);
CREATE TABLE relations (id TEXT PRIMARY KEY, "from" TEXT NOT NULL REFERENCES items(id), "to" TEXT NOT NULL REFERENCES items(id), word TEXT NOT NULL, word_id TEXT REFERENCES words(id), types TEXT, note TEXT, created TEXT);
CREATE TABLE item_values (item TEXT NOT NULL REFERENCES items(id), property TEXT NOT NULL, as_text TEXT, as_number NUMERIC, as_date TEXT, as_bool INTEGER);
CREATE TABLE relation_values (relation TEXT NOT NULL REFERENCES relations(id), property TEXT NOT NULL, as_text TEXT, as_number NUMERIC, as_date TEXT, as_bool INTEGER);"""
RESERVED = {"box", "items", "tags", "classes", "words", "relations", "item_values", "relation_values"}
COLUMN = {"integer": "as_number", "number": "as_number", "date": "as_date", "yes_no": "as_bool"}


def quote(name):
    return '"' + str(name).replace('"', '""') + '"'


def literal(value):
    """A value as SQL writes it: text in single quotes, a number as Python writes it, a boolean as 1 or 0."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return repr(value)
    return "'" + str(value).replace("'", "''") + "'"


def text(value):
    return value if isinstance(value, str) and value else None


def typed(box, name, value):
    """(as_text, as_number, as_date, as_bool) for a value, by its row's kind when it has one, else by what it is."""
    row = box.by_label.get(name)
    kind = row.get("value") if row else None
    if isinstance(value, bool):
        return None, None, None, value
    if isinstance(value, (int, float)):
        return None, value, None, None
    if kind == "date":
        return None, None, value, None
    return value, None, None, None


def values(box, table, owner, properties):
    """A row a value: several values of one property are several rows, in their order."""
    for name in sorted(properties or {}):
        value = plain(properties[name])
        if value is None:
            continue
        for one in several(value):
            cells = [owner, name, *typed(box, name, one)]
            yield f"INSERT INTO {table} VALUES ({', '.join(literal(c) for c in cells)});"


def statements(box):
    yield from TABLES.splitlines()
    memory = box.memory
    said = catalogue(memory)     # what a catalogue asks (Format.md §10); a level list as JSON, as `choices` is
    cells = [urn(memory.get('id') or box.root_name), memory.get('name') or box.root_name, text(memory.get('license')),
             said.get("summary"), said.get("language"), said.get("audience"), said.get("kind"),
             json.dumps(said["level"]) if "level" in said else None]
    yield f"INSERT INTO box VALUES ({', '.join(literal(c) for c in cells)});"
    for subject in said.get("subjects", []):
        yield f"INSERT INTO subjects VALUES ({literal(subject['name'])}, {literal(subject.get('iri'))});"
    classes = classify.classes(box)
    for i in sorted(box.items):
        item = box.items[i]
        meta = item["meta"]
        p = place_of(meta)
        start = end = None
        if meta["type"] == "event" and item["path"].endswith(".ics"):
            start, end = ics_dates(box.read(item["path"]).decode("utf-8", "replace"))
        cells = [urn(i), meta["title"], meta["type"], text(meta.get("created")), text(meta.get("modified")), text(meta.get("note")),
                 text(meta.get("originalURL")), p.get("lat") if "lng" in p else None, p.get("lng") if "lat" in p else None,
                 start or None, end or None, text(meta.get("iri"))]
        yield f"INSERT INTO items VALUES ({', '.join(literal(c) for c in cells)});"
        for tag in sorted({t for t in meta.get("tags") or [] if isinstance(t, str) and t}):
            yield f"INSERT INTO tags VALUES ({literal(urn(i))}, {literal(tag)});"
        for c in sorted(classes[i]):
            yield f"INSERT INTO classes VALUES ({literal(urn(i))}, {literal(urn(c))});"
        yield from values(box, "item_values", urn(i), meta.get("properties"))
    for i in sorted(box.rows):
        row = box.rows[i]
        ends = [urn(row[k]) if row.get(k) and uid(row[k]) in box.items else None for k in ("domain", "range")]
        required = row.get("required") if isinstance(row.get("required"), bool) else None
        preset = row.get("preset") if row.get("preset") not in ("", None) and not isinstance(row.get("preset"), (dict, list)) else None
        many = row.get("many") if isinstance(row.get("many"), bool) else None
        # The values offered, as a JSON array: one column, as SQLite has no lists.
        choices = [c for c in row.get("choices") or [] if isinstance(c, str)] if isinstance(row.get("choices"), list) else []
        cells = [urn(i), row.get("label"), "property" if "value" in row else "word", row.get("value"), text(row.get("inverse")),
                 text(row.get("emoji")), *ends, text(row.get("unit")), required, preset, many, text(row.get("iri")),
                 json.dumps(choices, ensure_ascii=False) if choices else None]
        yield f"INSERT INTO words VALUES ({', '.join(literal(c) for c in cells)});"
    for r in sorted(box.relations, key=lambda r: uid(r["id"])):
        source, target = uid(r["from"]), uid(r["to"]) if r.get("to") else None
        if source not in box.items or target not in box.items:
            continue
        row = box.row_of(r)
        cells = [urn(r["id"]), urn(source), urn(target), row.get("label") if row else reads(r),
                 urn(r["relation"]) if row else None, " ".join(types(r)) or None, text(r.get("note")), text(r.get("created"))]
        yield f"INSERT INTO relations VALUES ({', '.join(literal(c) for c in cells)});"
        yield from values(box, "relation_values", urn(r["id"]), r.get("properties"))
    # A view per class: its members, a column per property its rows give it (its own and those of what it is a kind of).
    titles, taken = {}, set(RESERVED)
    for c in sorted(box.classes, key=lambda c: (box.items[c]["meta"]["title"].casefold(), c)):
        name, n = box.items[c]["meta"]["title"], 2
        while name.casefold() in taken:
            name, n = f"{box.items[c]['meta']['title']} {n}", n + 1
        taken.add(name.casefold())
        titles[c] = name
    for c, name in titles.items():
        above = {c} | box.kinds_of(c)
        rows = sorted((r for r in box.rows.values() if "value" in r and r.get("domain") and uid(r["domain"]) in above),
                      key=lambda r: (str(r.get("label")), uid(r["id"])))
        columns = ["i.id", "i.title"] + [
            f"(SELECT v.{COLUMN.get(r['value'], 'as_text')} FROM item_values v WHERE v.item = i.id AND v.property = {literal(r.get('label'))}) AS {quote(r.get('label'))}"
            for r in rows if r.get("label") not in ("id", "title")]
        yield (f"CREATE VIEW {quote(name)} AS SELECT {', '.join(columns)} FROM items i JOIN classes c ON c.item = i.id "
               f"WHERE c.class = {literal(urn(c))};")



def script(box):
    head = f"-- {box.memory.get('name') or box.root_name}: a Souvenance Box as a SQLite database. A view per class.\n"
    return (head + "BEGIN;\n" + "\n".join(statements(box)) + "\nCOMMIT;\n").encode("utf-8")


def export(box):
    """The database file's bytes."""
    with tempfile.TemporaryDirectory() as work:
        path = os.path.join(work, "box.sqlite")
        db = sqlite3.connect(path)
        db.executescript(script(box).decode("utf-8"))
        db.close()
        with open(path, "rb") as f:
            return f.read()
