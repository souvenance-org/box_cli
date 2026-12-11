"""A Box read from a .mem or an unpacked folder (box-fixtures/Format.md §10). The only module that touches files.

Everything is kept as the JSON it came from: nothing here writes, so nothing can be lost.
"""
import datetime
import hashlib
import json
import os
import re
import time
import unicodedata
import zipfile

INDEX = {"memory.json", "relations.jsonl", "relation-labels.json", "stack.json", "film.json", "deck.json", "questions.json"}
EXPORT = ("ro-crate-metadata.json", "ro-crate-preview.html")
# The viewer's page at the Box's top, known by its mark: a Box's own index.html (a saved web page) stays an item.
VIEWER_PAGE = "index.html"
VIEWER_MARK = '<meta name="generator" content="Souvenance Box viewer">'
SIDECAR = ".meta.json"
STUBS = (".place.json", ".record.json")
# shortcut: the app's limits (Format.md §10 rule 1) are fixed here, add a flag when someone needs more
MAX_BYTES = 2 << 30
MAX_ENTRIES = 10_000
MAX_ENTRY = 512 << 20


class BoxError(Exception):
    """The Box cannot be read (exit code 3)."""


def limits(path, infos):
    """Refuse a package the app refuses to unpack (Format.md §10 rule 1), before anything is inflated."""
    if os.path.getsize(path) > MAX_BYTES or sum(i.file_size for i in infos) > MAX_BYTES:
        raise BoxError(f"{path}: over 2 GiB")
    if len(infos) > MAX_ENTRIES:
        raise BoxError(f"{path}: more than {MAX_ENTRIES} entries")
    for i in infos:
        if i.file_size > MAX_ENTRY:
            raise BoxError(f"{path}: {i.filename} is over 512 MiB")
        if i.file_size > 1 << 20 and i.file_size > 100 * i.compress_size:
            raise BoxError(f"{path}: {i.filename} expands more than 100 times")


def entry_name(info):
    """The entry's name read as UTF-8 also when the zip does not say so (Format.md §10); Python reads it as cp437."""
    if not info.flag_bits & 0x800:
        try:
            info.filename = info.orig_filename.encode("cp437").decode("utf-8")
        except UnicodeError:
            pass
    return info.filename


def boxes(path):
    """The Boxes at a path: the .mem or the Box folder itself, else the .mem files and Box folders in that folder, by
    name. Not the app's own boxes folder (Format.md §2), whose relations are in its logs."""
    if os.path.isfile(path) or os.path.isfile(os.path.join(path, "memory.json")):
        return [path]
    if not os.path.isdir(path):
        raise BoxError(f"{path}: not a .mem, a Box folder or a folder of them")
    inside = [os.path.join(path, n) for n in sorted(os.listdir(path)) if not n.startswith(".")]
    return [p for p in inside if (p.lower().endswith(".mem") and os.path.isfile(p)) or os.path.isfile(os.path.join(p, "memory.json"))]


def stamp(path):
    """What changes when a .mem is written again; None for a folder, which is read anew."""
    return (os.path.getmtime(path), os.path.getsize(path)) if os.path.isfile(path) else None


def place(meta):
    """An item's place as {lat, lng, radiusM}, from either shape (Format.md §4): a GeoJSON Feature, a Point with its
    longitude first and the reach as the property radius; or the shape before it, which is this one."""
    p = meta.get("place")
    if not isinstance(p, dict):
        return {}
    if p.get("type") != "Feature":
        return p
    geometry = p.get("geometry") if isinstance(p.get("geometry"), dict) else {}
    point = geometry.get("coordinates") if geometry.get("type") == "Point" else None
    found = {}
    if isinstance(point, list) and len(point) >= 2:
        found["lng"], found["lat"] = point[0], point[1]
    radius = (p.get("properties") if isinstance(p.get("properties"), dict) else {}).get("radius")
    if radius is not None:
        found["radiusM"] = radius
    return found


# How a built-in relation type reads from each end (Format.md §6): one table for every export.
READS = {"contains_person": ("shows", "is in"), "at_place": ("is at", "is the place of"),
         "at_event": ("is part of", "includes"), "is_source_for": ("is the source for", "is based on"),
         "related": ("is related to", "is related to"), "with_person": ("is with", "is with"),
         "parent_of": ("is parent of", "is child of"), "instance_of": ("is a", "has the example"),
         "subclass_of": ("is a kind of", "has the kind"), "cites": ("cites", "is cited by")}


def reads(relation, backwards=False):
    """A built-in relation's word, from its from end or backwards: the first of its types that has one, else related."""
    kind = next((t for t in [relation.get("type")] + types(relation) if t in READS), "related")
    return READS[kind][backwards]


def card_birthday(text):
    """The day of a vCard's BDAY as 1990-05-04, or None, also for a birthday without a year (as MetaExtractor)."""
    lines = text.replace("\r\n", "\n").replace("\n ", "").split("\n")
    line = next((x for x in lines if x.upper().startswith(("BDAY:", "BDAY;")) and ":" in x), None)
    found = line and re.match(r"(\d{4})-?(\d{2})-?(\d{2})", line.split(":", 1)[1].strip())
    if not found or f"X-APPLE-OMIT-YEAR={found[1]}" in line.upper():
        return None
    try:
        return datetime.date(*map(int, found.groups())).isoformat()
    except ValueError:
        return None


def uid(value):
    return str(value).upper()


KINDS = ("course", "reference", "collection", "research", "talk")
ISCED = ("Early childhood education", "Primary education", "Lower secondary education", "Upper secondary education",
         "Post-secondary non-tertiary education", "Short-cycle tertiary education", "Bachelor or equivalent level",
         "Master or equivalent level", "Doctoral or equivalent level")       # ISCED 2011, level 0 to 8
CATALOGUE = ("summary", "language", "subjects", "audience", "level", "kind")


def catalogue(memory):
    """What a catalogue asks of a Box (Format.md §2, §10), each member as the format reads it: `summary` and
    `audience` a text, `language` a BCP 47 tag, `subjects` a list of {name, iri?}, `level` a list of ISCED 2011 levels,
    `kind` one of KINDS. What does not read so is left out, a part of a list alone when the rest reads."""
    found = {}
    for key in ("summary", "audience"):
        if isinstance(memory.get(key), str) and memory[key].strip():
            found[key] = memory[key].strip()
    language = memory.get("language")
    if isinstance(language, str) and re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{1,8})*", language.strip()):
        found["language"] = language.strip()
    subjects = []
    for subject in memory["subjects"] if isinstance(memory.get("subjects"), list) else []:
        subject = {"name": subject} if isinstance(subject, str) else subject
        if isinstance(subject, dict) and isinstance(subject.get("name"), str) and subject["name"].strip():
            iri = subject.get("iri")
            named = {"name": subject["name"].strip()}
            if isinstance(iri, str) and re.fullmatch(r"https?://[^\s<>\"]+", iri):
                named["iri"] = iri
            if named not in subjects:
                subjects.append(named)
    if subjects:
        found["subjects"] = subjects
    levels = memory.get("level") if isinstance(memory.get("level"), list) else [memory.get("level")]
    levels = sorted({n for n in levels if isinstance(n, int) and not isinstance(n, bool) and 0 <= n < len(ISCED)})
    if levels:
        found["level"] = levels
    if memory.get("kind") in KINDS:
        found["kind"] = memory["kind"]
    return {key: found[key] for key in CATALOGUE if key in found}


def plain(value):
    """A property's value as the format reads it (Format.md §4): a string, number or boolean, or a list of them from
    which anything else is dropped; None for what is no value (an object, null, a list left empty)."""
    if isinstance(value, (str, int, float)):
        return value
    if isinstance(value, list):
        return [v for v in value if isinstance(v, (str, int, float))] or None
    return None


def several(value):
    """A value's values: a list's, else itself alone."""
    return value if isinstance(value, list) else [value]


class Box:
    def __init__(self, path):
        self.path = path
        self.prefix = ""          # the Box folder inside a .mem, with its slash
        self.findings = []        # (rule, where, message) met while reading
        self._zip = None
        self.changed = {}         # name → bytes read in place of the file's: what `web` writes differently
        if os.path.isdir(path):
            names = [os.path.relpath(os.path.join(d, f), path).replace(os.sep, "/")
                     for d, _, fs in os.walk(path) for f in fs]
        elif zipfile.is_zipfile(path):
            self._zip = zipfile.ZipFile(path)
            limits(path, self._zip.infolist())
            self._entries = {entry_name(i): i for i in self._zip.infolist() if not i.is_dir()}
            # Hidden files (.DS_Store, a Mac's ._name) never were items, and do not count when finding the Box's folder.
            names = [n for n in self._entries if not n.startswith("__MACOSX/") and not any(p.startswith(".") for p in n.split("/"))]
            if any(n.startswith("/") or ".." in n.split("/") for n in names):
                raise BoxError(f"{path}: an entry points outside the Box")
            tops = {n.split("/")[0] for n in names if "/" in n}
            if len(tops) == 1 and all("/" in n for n in names):
                self.prefix = tops.pop() + "/"
                names = [n[len(self.prefix):] for n in names]
        else:
            raise BoxError(f"{path}: not a .mem or a Box folder")
        self.names = sorted(n for n in names if not any(p.startswith(".") for p in n.split("/")))
        self.root_name = self.prefix.rstrip("/") or os.path.basename(os.path.abspath(path))
        if self._zip and not self.prefix:
            self.root_name = os.path.splitext(self.root_name)[0]
        self._load()

    def close(self):
        if self._zip:
            self._zip.close()

    def read(self, name):
        if name in self.changed:
            return self.changed[name]
        if self._zip:
            return self._zip.read(self._entries[self.prefix + name])
        with open(os.path.join(self.path, name), "rb") as f:
            return f.read()

    def size(self, name):
        """The file's size in bytes, from the zip's directory or the file system: no need to read it."""
        if name in self.changed:
            return len(self.changed[name])
        if self._zip:
            return self._entries[self.prefix + name].file_size
        return os.path.getsize(os.path.join(self.path, name))

    def is_viewer(self, name):
        """Whether the file is the viewer page the export made, not the Box's own."""
        return name == VIEWER_PAGE and VIEWER_MARK.encode() in self.read(name)[:2048]

    def modified(self, name):
        """When the file last changed, as a POSIX time; a zip entry's local date as written."""
        if self._zip:
            return time.mktime(self._entries[self.prefix + name].date_time + (0, 0, -1))
        return os.path.getmtime(os.path.join(self.path, name))

    def _json(self, name, rule):
        try:
            return json.loads(self.read(name).decode("utf-8"))
        except (ValueError, KeyError, OSError) as error:
            self.findings.append((rule, name, f"not valid JSON: {error}"))

    def _load(self):
        names = set(self.names)
        self.memory = self._json("memory.json", "E01") if "memory.json" in names else None
        if not isinstance(self.memory, dict) or not {"id", "name"} <= self.memory.keys():
            if not any(r == "E01" for r, _, _ in self.findings):
                self.findings.append(("E01", "memory.json", "missing, or without id and name"))
            self.memory = self.memory if isinstance(self.memory, dict) else {}

        self.items, self.content = {}, []     # id → item; every content file, with or without a sidecar
        for name in self.names:
            base = name.rsplit("/", 1)[-1]
            if base in INDEX or base in EXPORT or name.startswith("ro-crate-preview_files/") or self.is_viewer(name):
                continue
            if name.endswith(SIDECAR):
                if name[:-len(SIDECAR)] not in names:
                    self.findings.append(("E02", name, "a sidecar without its content file"))
                continue
            self.content.append(name)
            if name + SIDECAR not in names:
                self.findings.append(("W08", name, "a content file without a sidecar"))
                continue
            meta = self._json(name + SIDECAR, "E02")
            if meta is None:
                continue
            if not isinstance(meta, dict) or not all(meta.get(k) for k in ("id", "type", "title")):
                self.findings.append(("E02", name + SIDECAR, "no id, type or title"))
                continue
            if uid(meta["id"]) in self.items:
                self.findings.append(("E03", name + SIDECAR, f"item id {meta['id']} is used twice"))
                continue
            item = self.items[uid(meta["id"])] = {"id": uid(meta["id"]), "path": name, "meta": meta}
            # A contact's Born is its card's BDAY, over one in the sidecar; read, never written (Format.md §4).
            if meta["type"] == "person" and name.lower().endswith(".vcf"):
                day = card_birthday(self.read(name).decode("utf-8", "replace"))
                if day:
                    own = meta.get("properties") if isinstance(meta.get("properties"), dict) else {}
                    item["card_born"] = "Born" not in own
                    meta["properties"] = {**own, "Born": day}

        self.relations = []
        if "relations.jsonl" in names:
            seen = set()
            for number, line in enumerate(self.read("relations.jsonl").decode("utf-8", "replace").splitlines(), 1):
                if not line.strip():
                    continue
                try:
                    relation = json.loads(line)
                    relation["id"], relation["from"]
                except (ValueError, KeyError, TypeError):
                    self.findings.append(("E04", f"relations.jsonl:{number}", "not a relation"))
                    continue
                if uid(relation["id"]) in seen:
                    self.findings.append(("E03", f"relations.jsonl:{number}", f"relation id {relation['id']} is used twice"))
                    continue
                seen.add(uid(relation["id"]))
                self.relations.append(relation)

        # The Stack (Format.md §10): Sheet ids in the order the Box is told. One that does not read is no Stack.
        self.stack = []
        if "stack.json" in names:
            try:
                told = json.loads(self.read("stack.json"))
                self.stack = [uid(s) for s in told if isinstance(s, str)] if isinstance(told, list) else []
            except ValueError:
                pass

        rows = self._json("relation-labels.json", "E05") if "relation-labels.json" in names else []
        self.rows = {uid(r["id"]): r for r in rows or [] if isinstance(r, dict) and "id" in r}
        self.by_label = {r.get("label"): r for r in self.rows.values() if "value" in r}

        # A class is an item of type class (Format.md §3), what something "is a", either end of "is a kind of", or what a
        # row joins (plan 6.1): a Box from before the type has its classes as notes.
        self.is_a, self.kind_of = {}, {}
        for r in self.relations:
            if r.get("to") and "instance_of" in types(r):
                self.is_a.setdefault(uid(r["from"]), []).append(uid(r["to"]))
            if r.get("to") and "subclass_of" in types(r):
                self.kind_of.setdefault(uid(r["from"]), []).append(uid(r["to"]))
        named = {uid(r[k]) for r in self.rows.values() for k in ("domain", "range") if r.get(k)}
        self.classes = ({c for cs in self.is_a.values() for c in cs} | set(self.kind_of)
                        | {c for cs in self.kind_of.values() for c in cs} | named
                        | {i for i, item in self.items.items() if item["meta"].get("type") == "class"}) & set(self.items)

    def classes_of(self, item):
        """Every class the item is one of: what it "is a", and all those are a kind of (as Ontology.misfits)."""
        return self._up(self.is_a.get(item, []))

    def kinds_of(self, cls):
        """Every class the class is a kind of, all the way up."""
        return self._up(self.kind_of.get(cls, []))

    def _up(self, start):
        seen, todo = set(), list(start)
        while todo:
            found = todo.pop()
            if found not in seen:
                seen.add(found)
                todo += self.kind_of.get(found, [])
        return seen

    def format_version(self):
        """The highest schemaVersion of the Box's sidecars and relations, or None."""
        found = [x.get("schemaVersion") for x in [i["meta"] for i in self.items.values()] + self.relations]
        return max([v for v in found if isinstance(v, int) and not isinstance(v, bool)], default=None)

    def row_of(self, relation):
        return self.rows.get(uid(relation.get("relation") or ""))

    def digest(self):
        """The content digest of plan 6.5, the same for a .mem and its unpacked folder."""
        lines = []
        for name in self.names:
            if name in EXPORT or name.startswith("ro-crate-preview_files/") or self.is_viewer(name):
                continue
            path = unicodedata.normalize("NFC", name)
            lines.append((path.encode("utf-8"), hashlib.sha256(self.read(name)).hexdigest()))
        joined = b"".join(h.encode() + b"  " + p + b"\n" for p, h in sorted(lines))
        return "sha256:" + hashlib.sha256(joined).hexdigest()

    def export_state(self):
        """missing, current, stale, or unknown when the export carries no digest."""
        if EXPORT[0] not in self.names:
            return "missing"
        try:
            graph = json.loads(self.read(EXPORT[0]))["@graph"]
            stated = next(e for e in graph if e.get("@id") == "./").get("contentDigest")
        except (ValueError, KeyError, TypeError, StopIteration):
            return "stale"
        return "unknown" if stated is None else "current" if stated == self.digest() else "stale"


def types(relation):
    found = relation.get("types") or relation.get("type") or []
    return [found] if isinstance(found, str) else list(found)
